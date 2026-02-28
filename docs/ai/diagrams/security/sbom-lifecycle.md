# SBOM Lifecycle

Software Bill of Materials (SBOM) generation, storage, and retrieval flow.

## Overview

FullRestore generates SBOMs using Syft in SPDX 2.3 JSON format. SBOMs are stored in S3 with metadata in PostgreSQL, and can be downloaded via presigned URLs.

## SBOM Generation Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["Input Sources"]
        Repo["Repository Path"]
        Image["Container Image"]
    end

    subgraph Generator["SBOMGenerator"]
        Syft["Syft CLI"]
        Format["SPDX JSON Format"]
        Parse["Parse Output"]
    end

    subgraph Processing["Processing"]
        Extract["Extract Package Count"]
        VulnSum["Vulnerability Summary"]
    end

    subgraph Storage["Storage Layer"]
        S3[("S3/MinIO<br/>Full SBOM JSON")]
        PG[("PostgreSQL<br/>Metadata")]
    end

    Repo --> Syft
    Image --> Syft
    Syft --> Format --> Parse

    Parse --> Extract
    Parse --> VulnSum

    Parse --> S3
    Extract --> PG
    VulnSum --> PG

    style Generator fill:#24283b,stroke:#e0af68
    style Processing fill:#24283b,stroke:#bb9af7
    style Storage fill:#24283b,stroke:#9ece6a
```

## Storage Architecture

### Dual Storage Model

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph SBOM["SBOM Data"]
        Full["Full SBOM JSON<br/>(packages, licenses, deps)"]
        Meta["Metadata<br/>(counts, vulns)"]
    end

    subgraph S3["S3 Bucket"]
        Key["sboms/{deployment_id}/{timestamp}.json"]
    end

    subgraph PostgreSQL["PostgreSQL"]
        Record["sbom_records table"]
    end

    Full --> S3
    Meta --> PostgreSQL
    S3 -.->|"s3_key reference"| PostgreSQL

    style S3 fill:#24283b,stroke:#9ece6a
    style PostgreSQL fill:#24283b,stroke:#7aa2f7
```

### Database Schema

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
erDiagram
    deployments ||--o| sbom_records : has

    sbom_records {
        uuid id PK
        uuid deployment_id FK
        text sbom_s3_key
        int package_count
        jsonb vulnerability_summary
        int vuln_critical
        int vuln_high
        int vuln_medium
        int vuln_low
        timestamp created_at
    }

    deployments {
        uuid id PK
        string status
        string live_url
    }
```

**Key Fields:**
- `sbom_s3_key`: S3 path to full SBOM JSON
- `package_count`: Total packages detected
- `vulnerability_summary`: JSONB with severity counts
- Denormalized columns: `vuln_critical`, `vuln_high`, `vuln_medium`, `vuln_low`

## Complete Lifecycle Sequence

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    participant W as Worker
    participant SY as Syft
    participant S3 as S3/MinIO
    participant SVC as SBOMService
    participant PG as PostgreSQL
    participant API as FastAPI
    participant FE as Frontend

    Note over W,FE: Generation Phase
    W->>SY: generate(repo_path)
    SY->>SY: Scan packages
    SY-->>W: SPDX JSON

    Note over W,FE: Storage Phase
    W->>SVC: store_sbom(deployment_id, sbom_json)
    SVC->>S3: Upload JSON
    S3-->>SVC: sbom_s3_key
    SVC->>SVC: Extract package_count
    SVC->>PG: Upsert sbom_record
    PG-->>SVC: Record created
    SVC-->>W: Success

    Note over W,FE: Retrieval Phase
    FE->>API: GET /deployments/{id}/sbom
    API->>SVC: get_sbom(deployment_id)
    SVC->>PG: Get record
    PG-->>SVC: sbom_record
    SVC->>S3: Generate presigned URL
    S3-->>SVC: URL (1hr TTL)
    SVC-->>API: SBOMDownloadResponse
    API-->>FE: {download_url, metadata}
    FE->>S3: Download SBOM
    S3-->>FE: SBOM JSON file
```

## API Endpoints

### Download SBOM

```
GET /api/deployments/{deployment_id}/sbom
```

**Response:**
```json
{
  "download_url": "https://s3.../sboms/...?X-Amz-Signature=...",
  "expires_at": "2026-02-01T18:00:00Z",
  "package_count": 142,
  "vulnerability_summary": {
    "critical": 0,
    "high": 2,
    "medium": 5,
    "low": 12
  }
}
```

## SBOM Service Operations

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph SBOMService["SBOMService"]
        Store["store_sbom()<br/>Upload + Save metadata"]
        Get["get_sbom()<br/>Presigned URL + metadata"]
        GetRecord["get_sbom_record()<br/>Metadata only"]
        Delete["delete_sbom()<br/>Remove from S3 + DB"]
        Cleanup["cleanup_orphaned_sboms()<br/>Retention policy"]
    end

    subgraph Operations["Use Cases"]
        Deploy["After Deployment"]
        View["View in UI"]
        Destroy["Deployment Destroyed"]
        Cron["Periodic Cleanup"]
    end

    Deploy --> Store
    View --> Get
    Destroy --> Delete
    Cron --> Cleanup

    style SBOMService fill:#24283b,stroke:#bb9af7
```

### Operation Details

| Method | Purpose | Storage Impact |
|--------|---------|---------------|
| `store_sbom()` | Save after generation | S3 + PostgreSQL write |
| `get_sbom()` | Download with presigned URL | S3 presigned (1hr TTL) |
| `get_sbom_record()` | Metadata only | PostgreSQL read |
| `delete_sbom()` | Cleanup on destroy | S3 + PostgreSQL delete |
| `cleanup_orphaned_sboms()` | Retention (90 days) | S3 + PostgreSQL delete |

## SPDX JSON Structure

```json
{
  "spdxVersion": "SPDX-2.3",
  "dataLicense": "CC0-1.0",
  "SPDXID": "SPDXRef-DOCUMENT",
  "name": "fullrestore-deployment-abc123",
  "documentNamespace": "https://...",
  "creationInfo": {
    "created": "2026-02-01T12:00:00Z",
    "creators": ["Tool: syft-1.0.0"],
    "licenseListVersion": "3.19"
  },
  "packages": [
    {
      "SPDXID": "SPDXRef-Package-npm-express-4.18.2",
      "name": "express",
      "versionInfo": "4.18.2",
      "supplier": "NOASSERTION",
      "downloadLocation": "https://registry.npmjs.org/...",
      "licenseConcluded": "MIT",
      "externalRefs": [
        {
          "referenceCategory": "PACKAGE-MANAGER",
          "referenceType": "purl",
          "referenceLocator": "pkg:npm/express@4.18.2"
        }
      ]
    }
  ],
  "relationships": [
    {
      "spdxElementId": "SPDXRef-DOCUMENT",
      "relatedSpdxElement": "SPDXRef-Package-npm-express-4.18.2",
      "relationshipType": "DESCRIBES"
    }
  ]
}
```

## Vulnerability Summary Model

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
classDiagram
    class VulnerabilitySummary {
        +int critical
        +int high
        +int medium
        +int low
    }

    class SBOMRecord {
        +UUID id
        +UUID deployment_id
        +str sbom_s3_key
        +int package_count
        +VulnerabilitySummary vulnerability_summary
        +datetime created_at
    }

    SBOMRecord --> VulnerabilitySummary
```

## Cleanup & Retention

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Triggers["Cleanup Triggers"]
        Destroy["Deployment Destroyed"]
        Cron["Celery Beat<br/>(Daily)"]
    end

    subgraph Cleanup["Cleanup Tasks"]
        DeleteOne["cleanup_deployment_artifacts()"]
        DeleteOld["cleanup_old_sboms()"]
    end

    subgraph Policy["Retention Policy"]
        Active["Active deployments: Keep forever"]
        Destroyed["Destroyed: 90 days"]
        Orphaned["Orphaned: Delete"]
    end

    Destroy --> DeleteOne
    Cron --> DeleteOld

    DeleteOne --> Policy
    DeleteOld --> Policy

    style Policy fill:#24283b,stroke:#e0af68
```

**Retention Rules:**
- Active deployments: SBOM kept indefinitely
- Destroyed deployments: SBOM deleted after 90 days
- Orphaned SBOMs (no deployment): Immediate deletion

## Code Location

```
backend/src/
├── security/
│   └── sbom.py              # SBOMGenerator class
├── services/
│   └── sbom_service.py      # SBOMService class
├── models/
│   └── sbom_record.py       # Pydantic models
└── workers/
    └── cleanup_worker.py    # Retention tasks
```

## Related Diagrams

- [Security Pipeline](./security-pipeline.md) - SBOM in security context
- [Data Flow](../architecture/data-flow.md) - Full data flow
- [Component Overview](../architecture/component-overview.md) - Service architecture
