"""
GitHub IP range service for webhook security.
T200 Phase 0.3 - Fetches and caches GitHub IP ranges for allowlisting.
"""

import ipaddress
import logging
import time

import httpx

logger = logging.getLogger(__name__)


class GitHubIPService:
    """Service to fetch and cache GitHub IP ranges."""

    GITHUB_META_URL = "https://api.github.com/meta"
    CACHE_TTL = 3600  # 1 hour cache

    def __init__(self) -> None:
        self._webhook_cidrs: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        self._actions_cidrs: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        self._last_fetch: float = 0

    async def refresh_ip_ranges(self) -> bool:
        """Fetch GitHub IP ranges from /meta endpoint.

        Returns:
            True if refresh succeeded
        """
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    self.GITHUB_META_URL,
                    headers={"Accept": "application/vnd.github+json"},
                )
                response.raise_for_status()
                data = response.json()

            self._webhook_cidrs = self._parse_cidrs(data.get("hooks", []))
            self._actions_cidrs = self._parse_cidrs(data.get("actions", []))
            self._last_fetch = time.time()

            logger.info(
                f"Refreshed GitHub IP ranges: {len(self._webhook_cidrs)} webhook CIDRs, "
                f"{len(self._actions_cidrs)} actions CIDRs"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to fetch GitHub IP ranges: {e}")
            return False

    def _parse_cidrs(self, cidr_strings: list[str]) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        """Parse CIDR strings into network objects.

        Args:
            cidr_strings: List of CIDR notation strings

        Returns:
            List of parsed network objects
        """
        networks = []
        for cidr in cidr_strings:
            try:
                networks.append(ipaddress.ip_network(cidr, strict=False))
            except ValueError as e:
                logger.warning(f"Invalid CIDR {cidr}: {e}")
        return networks

    def _is_cache_valid(self) -> bool:
        """Check if cached IP ranges are still valid."""
        return self._last_fetch > 0 and time.time() - self._last_fetch < self.CACHE_TTL and len(self._webhook_cidrs) > 0

    async def is_github_webhook_ip(self, ip_address: str) -> bool:
        """Check if an IP address is in GitHub's webhook IP ranges.

        Args:
            ip_address: IP address to check

        Returns:
            True if IP is in GitHub's webhook range
        """
        # Refresh cache if needed
        if not self._is_cache_valid():
            await self.refresh_ip_ranges()

        # If still no data, fail open (allow request)
        if not self._webhook_cidrs:
            logger.warning("No GitHub IP ranges cached, allowing request")
            return True

        try:
            ip = ipaddress.ip_address(ip_address)
            return any(ip in network for network in self._webhook_cidrs)
        except ValueError as e:
            logger.warning(f"Invalid IP address {ip_address}: {e}")
            return False

    async def is_github_actions_ip(self, ip_address: str) -> bool:
        """Check if an IP address is in GitHub Actions IP ranges.

        Args:
            ip_address: IP address to check

        Returns:
            True if IP is in GitHub Actions range
        """
        if not self._is_cache_valid():
            await self.refresh_ip_ranges()

        if not self._actions_cidrs:
            logger.warning("No GitHub Actions IP ranges cached, allowing request")
            return True

        try:
            ip = ipaddress.ip_address(ip_address)
            return any(ip in network for network in self._actions_cidrs)
        except ValueError as e:
            logger.warning(f"Invalid IP address {ip_address}: {e}")
            return False

    @property
    def webhook_cidr_count(self) -> int:
        """Get number of cached webhook CIDRs."""
        return len(self._webhook_cidrs)


# Singleton instance
github_ip_service = GitHubIPService()
