"""
DigitalOcean Logs Service.
Fetches and streams build/deploy logs from DigitalOcean App Platform.

This service connects to the DO API to retrieve real-time build and deployment logs,
forwarding them to the frontend via the existing log service infrastructure.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from enum import Enum

import httpx
import websockets
from websockets.exceptions import ConnectionClosed

logger = logging.getLogger(__name__)


class DOLogType(str, Enum):
    """DigitalOcean log types."""

    BUILD = "BUILD"
    DEPLOY = "DEPLOY"
    RUN = "RUN"
    RUN_RESTARTED = "RUN_RESTARTED"


class DOLogsService:
    """Service for fetching and streaming DigitalOcean logs.

    Supports:
    - App Platform build/deploy logs via WebSocket streaming
    - Polling fallback for environments without WebSocket support
    """

    BASE_URL = "https://api.digitalocean.com/v2"

    def __init__(self) -> None:
        self._active_connections: dict[str, bool] = {}

    async def stream_app_logs(
        self,
        do_token: str,
        app_id: str,
        deployment_id: str,
        log_type: DOLogType,
        output_callback: Callable[[str, str], Awaitable[None]],
        timeout_seconds: int = 600,
    ) -> None:
        """Stream logs from a DigitalOcean App Platform deployment.

        Args:
            do_token: DigitalOcean API token
            app_id: App ID from Terraform output
            deployment_id: Deployment ID from Terraform output
            log_type: Type of logs to stream (BUILD, DEPLOY, RUN)
            output_callback: Async callback for each log line (line, log_type)
            timeout_seconds: Maximum time to stream logs
        """
        stream_key = f"{app_id}:{deployment_id}:{log_type.value}"
        self._active_connections[stream_key] = True

        try:
            # First, get the WebSocket URL from DO API
            live_url = await self._get_logs_live_url(
                do_token=do_token,
                app_id=app_id,
                deployment_id=deployment_id,
                log_type=log_type,
            )

            if live_url:
                await self._stream_via_websocket(
                    live_url=live_url,
                    stream_key=stream_key,
                    output_callback=output_callback,
                    timeout_seconds=timeout_seconds,
                )
            else:
                # Fallback to polling if WebSocket URL not available
                await self._poll_logs(
                    do_token=do_token,
                    app_id=app_id,
                    deployment_id=deployment_id,
                    log_type=log_type,
                    stream_key=stream_key,
                    output_callback=output_callback,
                    timeout_seconds=timeout_seconds,
                )

        except Exception as e:
            logger.error(f"Error streaming DO logs: {e}")
            await output_callback(f"Error fetching logs: {e!s}", "stderr")
        finally:
            self._active_connections.pop(stream_key, None)

    async def _get_logs_live_url(
        self,
        do_token: str,
        app_id: str,
        deployment_id: str,
        log_type: DOLogType,
    ) -> str | None:
        """Get the WebSocket URL for streaming logs.

        Args:
            do_token: DigitalOcean API token
            app_id: App ID
            deployment_id: Deployment ID
            log_type: Type of logs

        Returns:
            WebSocket URL for streaming, or None if not available
        """
        url = f"{self.BASE_URL}/apps/{app_id}/deployments/{deployment_id}/logs"
        params = {
            "type": log_type.value,
            "follow": "true",
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    url,
                    params=params,
                    headers={
                        "Authorization": f"Bearer {do_token}",
                        "Content-Type": "application/json",
                    },
                    timeout=30.0,
                )

                if response.status_code == 200:
                    data = response.json()
                    live_url = data.get("live_url")
                    if live_url:
                        logger.info(f"Got DO logs WebSocket URL for {app_id}")
                        return live_url

                    # If no live_url, check for historic_urls
                    historic_urls = data.get("historic_urls", [])
                    if historic_urls:
                        logger.info(f"Got {len(historic_urls)} historic log URLs")
                        # Return first historic URL (we'll handle fetching differently)
                        return None

                elif response.status_code == 404:
                    logger.warning(f"Logs not found for deployment {deployment_id}")
                else:
                    logger.error(f"Failed to get DO logs URL: {response.status_code}")

        except Exception as e:
            logger.error(f"Error getting DO logs URL: {e}")

        return None

    async def _stream_via_websocket(
        self,
        live_url: str,
        stream_key: str,
        output_callback: Callable[[str, str], Awaitable[None]],
        timeout_seconds: int,
    ) -> None:
        """Stream logs via WebSocket connection.

        Args:
            live_url: WebSocket URL (wss://)
            stream_key: Unique key for this stream
            output_callback: Callback for log lines
            timeout_seconds: Maximum streaming time
        """
        try:
            async with asyncio.timeout(timeout_seconds):
                async with websockets.connect(live_url) as ws:
                    logger.info(f"Connected to DO logs WebSocket: {stream_key}")

                    while self._active_connections.get(stream_key, False):
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=30.0)

                            # DO sends logs as plain text, one line at a time
                            if isinstance(message, bytes):
                                message = message.decode("utf-8")

                            # Process each line
                            for line in message.splitlines():
                                if line.strip():
                                    await output_callback(line, "do_build")

                        except TimeoutError:
                            # No message received, send heartbeat check
                            continue
                        except ConnectionClosed:
                            logger.info(f"DO WebSocket closed for {stream_key}")
                            break

        except TimeoutError:
            logger.warning(f"DO log stream timed out after {timeout_seconds}s")
            await output_callback("Log stream timed out", "system")
        except Exception as e:
            logger.error(f"WebSocket streaming error: {e}")
            raise

    async def _poll_logs(
        self,
        do_token: str,
        app_id: str,
        deployment_id: str,
        log_type: DOLogType,
        stream_key: str,
        output_callback: Callable[[str, str], Awaitable[None]],
        timeout_seconds: int,
        poll_interval: float = 2.0,
    ) -> None:
        """Poll logs as fallback when WebSocket is not available.

        Args:
            do_token: DigitalOcean API token
            app_id: App ID
            deployment_id: Deployment ID
            log_type: Type of logs
            stream_key: Unique key for this stream
            output_callback: Callback for log lines
            timeout_seconds: Maximum polling time
            poll_interval: Seconds between polls
        """
        url = f"{self.BASE_URL}/apps/{app_id}/deployments/{deployment_id}/logs"
        params = {"type": log_type.value}
        seen_lines: set[str] = set()

        try:
            async with asyncio.timeout(timeout_seconds):
                async with httpx.AsyncClient() as client:
                    while self._active_connections.get(stream_key, False):
                        try:
                            response = await client.get(
                                url,
                                params=params,
                                headers={
                                    "Authorization": f"Bearer {do_token}",
                                    "Content-Type": "application/json",
                                },
                                timeout=30.0,
                            )

                            if response.status_code == 200:
                                data = response.json()

                                # Process historic URLs if available
                                historic_urls = data.get("historic_urls", [])
                                for hist_url in historic_urls:
                                    await self._fetch_and_output_logs(
                                        client=client,
                                        log_url=hist_url,
                                        seen_lines=seen_lines,
                                        output_callback=output_callback,
                                    )

                            await asyncio.sleep(poll_interval)

                        except httpx.TimeoutException:
                            logger.warning("Timeout polling DO logs")
                            continue

        except TimeoutError:
            logger.warning(f"DO log polling timed out after {timeout_seconds}s")

    async def _fetch_and_output_logs(
        self,
        client: httpx.AsyncClient,
        log_url: str,
        seen_lines: set[str],
        output_callback: Callable[[str, str], Awaitable[None]],
    ) -> None:
        """Fetch logs from a URL and output new lines.

        Args:
            client: HTTP client
            log_url: URL to fetch logs from
            seen_lines: Set of already-seen log lines
            output_callback: Callback for new log lines
        """
        try:
            response = await client.get(log_url, timeout=30.0)
            if response.status_code == 200:
                content = response.text
                for line in content.splitlines():
                    if line.strip() and line not in seen_lines:
                        seen_lines.add(line)
                        await output_callback(line, "do_build")
        except Exception as e:
            logger.warning(f"Error fetching logs from {log_url}: {e}")

    def stop_stream(self, app_id: str, deployment_id: str, log_type: DOLogType) -> None:
        """Stop an active log stream.

        Args:
            app_id: App ID
            deployment_id: Deployment ID
            log_type: Type of logs
        """
        stream_key = f"{app_id}:{deployment_id}:{log_type.value}"
        self._active_connections[stream_key] = False
        logger.info(f"Stopped DO log stream: {stream_key}")

    async def get_deployment_status(
        self,
        do_token: str,
        app_id: str,
    ) -> dict | None:
        """Get the current deployment status for an app.

        Args:
            do_token: DigitalOcean API token
            app_id: App ID

        Returns:
            Deployment status dict or None
        """
        url = f"{self.BASE_URL}/apps/{app_id}"

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    url,
                    headers={
                        "Authorization": f"Bearer {do_token}",
                        "Content-Type": "application/json",
                    },
                    timeout=30.0,
                )

                if response.status_code == 200:
                    data = response.json()
                    app = data.get("app", {})
                    return {
                        "id": app.get("id"),
                        "name": app.get("spec", {}).get("name"),
                        "active_deployment_id": app.get("active_deployment", {}).get("id"),
                        "in_progress_deployment_id": app.get("in_progress_deployment", {}).get("id"),
                        "live_url": app.get("live_url"),
                        "phase": app.get("active_deployment", {}).get("phase"),
                    }

        except Exception as e:
            logger.error(f"Error getting DO app status: {e}")

        return None

    async def wait_for_deployment_completion(
        self,
        do_token: str,
        app_id: str,
        output_callback: Callable[[str, str], Awaitable[None]],
        timeout_seconds: int = 600,
        poll_interval: float = 5.0,
    ) -> bool:
        """Wait for a DO deployment to complete while streaming logs.

        This method monitors the deployment status and streams build logs
        until the deployment completes or times out.

        Args:
            do_token: DigitalOcean API token
            app_id: App ID
            output_callback: Callback for log lines
            timeout_seconds: Maximum wait time
            poll_interval: Seconds between status checks

        Returns:
            True if deployment succeeded, False otherwise
        """
        await output_callback("Waiting for DigitalOcean deployment...", "system")

        try:
            async with asyncio.timeout(timeout_seconds):
                while True:
                    status = await self.get_deployment_status(do_token, app_id)

                    if not status:
                        await asyncio.sleep(poll_interval)
                        continue

                    in_progress_id = status.get("in_progress_deployment_id")
                    phase = status.get("phase")

                    # Check if there's an in-progress deployment
                    if in_progress_id:
                        # Start streaming build logs for in-progress deployment
                        await output_callback(f"DO deployment in progress: {in_progress_id}", "system")

                        # Stream build logs
                        await self.stream_app_logs(
                            do_token=do_token,
                            app_id=app_id,
                            deployment_id=in_progress_id,
                            log_type=DOLogType.BUILD,
                            output_callback=output_callback,
                            timeout_seconds=timeout_seconds,
                        )

                        # After streaming ends, check status again
                        status = await self.get_deployment_status(do_token, app_id)

                    # Check deployment phase
                    if phase == "ACTIVE":
                        await output_callback(f"DO deployment completed. Live URL: {status.get('live_url')}", "system")
                        return True
                    elif phase in ["ERROR", "FAILED", "CANCELED"]:
                        await output_callback(f"DO deployment failed with phase: {phase}", "stderr")
                        return False

                    await asyncio.sleep(poll_interval)

        except TimeoutError:
            await output_callback(f"Timed out waiting for DO deployment after {timeout_seconds}s", "stderr")
            return False


# Singleton instance
do_logs_service = DOLogsService()
