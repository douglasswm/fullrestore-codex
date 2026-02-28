"""
Unit tests for analysis_service.
T044 [US1] - Tests for repository analysis functionality.
"""

from src.models.project_type import ProjectType
from src.services.analysis_service import AnalysisService


class TestProjectTypeDetection:
    """Test project type detection from file patterns."""

    def test_nextjs_detected_by_config_file(self) -> None:
        """Next.js projects detected by next.config.* files."""
        service = AnalysisService()

        # next.config.js is in the detection files
        assert service.PROJECT_DETECTION_FILES.get("next.config.js") == ProjectType.NEXTJS
        assert service.PROJECT_DETECTION_FILES.get("next.config.mjs") == ProjectType.NEXTJS
        assert service.PROJECT_DETECTION_FILES.get("next.config.ts") == ProjectType.NEXTJS

    def test_react_detected_by_vite_config(self) -> None:
        """React projects detected by vite.config.* files."""
        service = AnalysisService()

        assert service.PROJECT_DETECTION_FILES.get("vite.config.js") == ProjectType.REACT
        assert service.PROJECT_DETECTION_FILES.get("vite.config.ts") == ProjectType.REACT

    def test_nuxt_detected_by_config(self) -> None:
        """Nuxt projects detected by nuxt.config.* files."""
        service = AnalysisService()

        assert service.PROJECT_DETECTION_FILES.get("nuxt.config.js") == ProjectType.NUXT
        assert service.PROJECT_DETECTION_FILES.get("nuxt.config.ts") == ProjectType.NUXT

    def test_astro_detected_by_config(self) -> None:
        """Astro projects detected by astro.config.* files."""
        service = AnalysisService()

        assert service.PROJECT_DETECTION_FILES.get("astro.config.mjs") == ProjectType.ASTRO


class TestDependencyIndicators:
    """Test project type detection from package.json dependencies."""

    def test_next_dependency_indicates_nextjs(self) -> None:
        """'next' dependency indicates Next.js project."""
        service = AnalysisService()

        assert service.DEPENDENCY_INDICATORS.get("next") == ProjectType.NEXTJS

    def test_react_dependency_indicates_react(self) -> None:
        """'react' dependency indicates React project."""
        service = AnalysisService()

        assert service.DEPENDENCY_INDICATORS.get("react") == ProjectType.REACT

    def test_express_dependency_indicates_node(self) -> None:
        """'express' dependency indicates Node.js API project."""
        service = AnalysisService()

        assert service.DEPENDENCY_INDICATORS.get("express") == ProjectType.NODE

    def test_vue_dependency_indicates_vue(self) -> None:
        """'vue' dependency indicates Vue project."""
        service = AnalysisService()

        assert service.DEPENDENCY_INDICATORS.get("vue") == ProjectType.VUE


class TestEnvVarValidation:
    """Test environment variable name validation."""

    def test_looks_like_env_var_uppercase_snake_case(self) -> None:
        """UPPER_SNAKE_CASE names are valid env vars."""
        service = AnalysisService()

        assert service._looks_like_env_var("DATABASE_URL") is True
        assert service._looks_like_env_var("API_KEY") is True
        assert service._looks_like_env_var("NEXT_PUBLIC_API_URL") is True

    def test_looks_like_env_var_uppercase_no_underscore(self) -> None:
        """All uppercase names without underscores are valid."""
        service = AnalysisService()

        assert service._looks_like_env_var("TOKEN") is True
        assert service._looks_like_env_var("DEBUG") is True
        assert service._looks_like_env_var("PORT") is True

    def test_looks_like_env_var_rejects_camel_case(self) -> None:
        """camelCase names are not valid env vars."""
        service = AnalysisService()

        assert service._looks_like_env_var("databaseUrl") is False
        assert service._looks_like_env_var("apiKey") is False

    def test_looks_like_env_var_rejects_lowercase(self) -> None:
        """All lowercase names are not valid env vars."""
        service = AnalysisService()

        assert service._looks_like_env_var("token") is False
        assert service._looks_like_env_var("config") is False

    def test_looks_like_env_var_rejects_short_names(self) -> None:
        """Single character names are rejected."""
        service = AnalysisService()

        assert service._looks_like_env_var("x") is False
        assert service._looks_like_env_var("A") is False


class TestEnvFileParsingPatterns:
    """Test .env file parsing functionality."""

    def test_parse_env_file_extracts_vars(self) -> None:
        """Parse .env file content extracts valid env vars."""
        service = AnalysisService()

        content = """
# Comment
DATABASE_URL=postgres://localhost/db
API_KEY=secret123
DEBUG=true
export SECRET_KEY=mysecret
"""
        result = service._parse_env_file(content)

        assert "DATABASE_URL" in result
        assert "API_KEY" in result
        assert "DEBUG" in result
        assert "SECRET_KEY" in result

    def test_parse_env_file_ignores_invalid(self) -> None:
        """Parse .env file ignores non-UPPER_SNAKE_CASE names."""
        service = AnalysisService()

        content = """
DATABASE_URL=postgres://localhost/db
lowercase_var=value
camelCaseVar=value
VALID_VAR=value
"""
        result = service._parse_env_file(content)

        assert "DATABASE_URL" in result
        assert "VALID_VAR" in result
        assert "lowercase_var" not in result
        assert "camelCaseVar" not in result


class TestOutputDirectories:
    """Test framework output directory defaults."""

    def test_nextjs_output_directory(self) -> None:
        """Next.js uses .next output directory."""
        service = AnalysisService()

        assert service.OUTPUT_DIRECTORIES.get(ProjectType.NEXTJS) == ".next"

    def test_react_output_directory(self) -> None:
        """React uses dist output directory."""
        service = AnalysisService()

        assert service.OUTPUT_DIRECTORIES.get(ProjectType.REACT) == "dist"

    def test_astro_output_directory(self) -> None:
        """Astro uses dist output directory."""
        service = AnalysisService()

        assert service.OUTPUT_DIRECTORIES.get(ProjectType.ASTRO) == "dist"
