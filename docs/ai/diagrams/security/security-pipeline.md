# Security Pipeline

DevSecOps pipeline with five security scanners running in sequence before infrastructure deployment.

## Pipeline Overview

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["Input"]
        Code["Repository Code"]
        TF["Terraform Files"]
    end

    subgraph Pipeline["Security Pipeline"]
        direction TB

        subgraph Blocking["Blocking Scanners"]
            GL["Gitleaks<br/>Secret Detection"]
            TR["Trivy<br/>Vulnerability Scan"]
            CH["Checkov<br/>IaC Security"]
            OP["OPA<br/>Policy Engine"]
        end

        subgraph NonBlocking["Non-Blocking"]
            SY["Syft<br/>SBOM Generation"]
        end
    end

    subgraph Decision["Gate Decision"]
        Check{{"All Pass?"}}
    end

    subgraph Output["Output"]
        Pass["Pipeline Pass<br/>Continue to Deploy"]
        Fail["Pipeline Fail<br/>Block Deployment"]
        SBOM["SBOM JSON<br/>Stored to S3"]
    end

    Code --> GL
    GL --> TR
    TR --> CH
    CH --> OP
    OP --> Check

    Code --> SY
    SY --> SBOM

    Check -->|"Yes"| Pass
    Check -->|"No"| Fail

    style Blocking fill:#24283b,stroke:#f7768e
    style NonBlocking fill:#24283b,stroke:#9ece6a
    style Decision fill:#24283b,stroke:#e0af68
```

## Scanner Details

### 1. Gitleaks - Secret Detection

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        Repo["Repository Files"]
    end

    subgraph Gitleaks["Gitleaks Scanner"]
        Scan["gitleaks detect"]
        Rules["Default + Custom Rules"]
        Parse["Parse JSON Output"]
    end

    subgraph Output
        Result["SecurityResult"]
        Findings["SecretFindings[]"]
    end

    Repo --> Scan
    Rules --> Scan
    Scan --> Parse --> Result
    Parse --> Findings

    style Gitleaks fill:#24283b,stroke:#f7768e
```

**Detects:**
- API keys and tokens
- Private keys (RSA, SSH)
- Cloud provider credentials
- Database connection strings
- JWT secrets

**Blocking Behavior:** **ALWAYS BLOCKS** if secrets found

---

### 2. Trivy - Vulnerability Scanning

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        FS["Filesystem"]
        Image["Container Image"]
    end

    subgraph Trivy["Trivy Scanner"]
        Scan["trivy scan"]
        VulnDB["Vulnerability Database"]
        Parse["Parse Results"]
    end

    subgraph Output
        Result["SecurityResult"]
        Vulns["Vulnerability[]"]
    end

    FS --> Scan
    Image --> Scan
    VulnDB --> Scan
    Scan --> Parse --> Result
    Parse --> Vulns

    style Trivy fill:#24283b,stroke:#7dcfff
```

**Scans:**
- OS packages (Alpine, Debian, etc.)
- Language packages (npm, pip, go.mod)
- Container images
- Terraform files

**Blocking Behavior:** Blocks on **CRITICAL** severity CVEs

---

### 3. Checkov - IaC Security

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        TF["Terraform Files"]
    end

    subgraph Checkov["Checkov Scanner"]
        Scan["checkov -f"]
        Policies["CIS Benchmarks<br/>Custom Policies"]
        Parse["Parse Results"]
    end

    subgraph Output
        Result["SecurityResult"]
        Checks["FailedCheck[]"]
    end

    TF --> Scan
    Policies --> Scan
    Scan --> Parse --> Result
    Parse --> Checks

    style Checkov fill:#24283b,stroke:#9ece6a
```

**Checks:**
- Encryption at rest/transit
- Public access settings
- IAM/RBAC configurations
- Network security groups
- Logging and monitoring

**Blocking Behavior:** Blocks on **security-critical** failed checks

---

### 4. OPA - Policy Engine

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        TF["Terraform JSON"]
    end

    subgraph OPA["OPA Policy Engine"]
        Evaluate["opa evaluate"]
        Policies["Rego Policies"]
        Parse["Parse Decision"]
    end

    subgraph Output
        Result["SecurityResult"]
        Violations["PolicyViolation[]"]
    end

    TF --> Evaluate
    Policies --> Evaluate
    Evaluate --> Parse --> Result
    Parse --> Violations

    style OPA fill:#24283b,stroke:#bb9af7
```

**Enforces:**
- Resource naming conventions
- Required tags/labels
- Cost guardrails
- Region restrictions
- Provider-specific policies

**Default Policy:** Deny-by-default with explicit allow rules

---

### 5. Syft - SBOM Generation

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        Repo["Repository"]
        Image["Container Image"]
    end

    subgraph Syft["Syft Generator"]
        Scan["syft scan"]
        Format["--output spdx-json"]
        Parse["Parse SBOM"]
    end

    subgraph Output
        SBOM["SBOM JSON"]
        Meta["Package Metadata"]
    end

    subgraph Storage
        S3[("S3/MinIO")]
        PG[("PostgreSQL")]
    end

    Repo --> Scan
    Image --> Scan
    Scan --> Format --> Parse
    Parse --> SBOM
    Parse --> Meta

    SBOM --> S3
    Meta --> PG

    style Syft fill:#24283b,stroke:#e0af68
```

**Generates:**
- SPDX 2.3 JSON format
- Full package inventory
- License information
- Dependency relationships

**Blocking Behavior:** **NEVER BLOCKS** - always generates

## Pipeline Orchestration

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    participant W as Worker
    participant GL as Gitleaks
    participant TR as Trivy
    participant CH as Checkov
    participant OP as OPA
    participant SY as Syft
    participant S3 as S3

    W->>GL: scan(repo_path)
    GL-->>W: SecurityResult

    alt Secrets Found
        W->>W: FAIL - Block deployment
    else No Secrets
        W->>TR: scan(repo_path)
        TR-->>W: SecurityResult

        alt Critical CVEs
            W->>W: FAIL - Block deployment
        else No Critical
            W->>CH: scan(terraform_path)
            CH-->>W: SecurityResult

            alt Security Violations
                W->>W: FAIL - Block deployment
            else Checks Pass
                W->>OP: evaluate(terraform_json)
                OP-->>W: SecurityResult

                alt Policy Violations
                    W->>W: FAIL - Block deployment
                else Policy Pass
                    W->>W: PASS - Continue
                end
            end
        end
    end

    par SBOM Generation (parallel)
        W->>SY: generate(repo_path)
        SY-->>W: SBOM JSON
        W->>S3: Upload SBOM
    end
```

## Result Aggregation

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Results["Individual Results"]
        GLR["Gitleaks<br/>passed: bool<br/>should_block: bool"]
        TRR["Trivy<br/>passed: bool<br/>should_block: bool"]
        CHR["Checkov<br/>passed: bool<br/>should_block: bool"]
        OPR["OPA<br/>passed: bool<br/>should_block: bool"]
        SYR["Syft<br/>should_block: false"]
    end

    subgraph Aggregation["SecurityPipelineResult"]
        Aggregate["Aggregate"]
        Overall{{"Any should_block?"}}
    end

    subgraph Final["Final Result"]
        Pass["passed: true<br/>message: All checks passed"]
        Fail["passed: false<br/>message: {blocking issues}"]
    end

    GLR --> Aggregate
    TRR --> Aggregate
    CHR --> Aggregate
    OPR --> Aggregate
    SYR --> Aggregate

    Aggregate --> Overall
    Overall -->|"No"| Pass
    Overall -->|"Yes"| Fail

    style Aggregation fill:#24283b,stroke:#e0af68
```

## Scanner Configuration

| Scanner | should_block | Failure Condition |
|---------|-------------|-------------------|
| Gitleaks | `True` | Any secrets found |
| Trivy | `True` | Critical severity CVEs |
| Checkov | `True` | Security-critical checks fail |
| OPA | `True` | Policy violations |
| Syft | `False` | Never (non-blocking) |

## Code Location

```
backend/src/security/
├── __init__.py
├── security_pipeline.py    # Pipeline orchestration
├── gitleaks.py             # GitleaksScanner
├── trivy.py                # TrivyScanner
├── checkov.py              # CheckovScanner
├── opa.py                  # OPAScanner
├── sbom.py                 # SBOMGenerator
└── security_result.py      # Result models
```

## Related Diagrams

- [SBOM Lifecycle](./sbom-lifecycle.md) - SBOM storage and retrieval
- [Data Flow](../architecture/data-flow.md) - Full pipeline context
- [Four-Plane Model](../architecture/four-plane-model.md) - Execution plane
