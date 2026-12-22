# KosiRakshak architecture

## System
```mermaid
flowchart LR
  UI[React + Vite] -->|REST, JWT| API[FastAPI]
  API --> DB[(PostgreSQL + PostGIS)]
  API --> FILES[Uploaded photos and rasters]
  API --> AI[Local ML: incident classifier, flood model]
```

## Database (foreign keys, from the models)
```mermaid
erDiagram
  blocks ||--o{ incidents : has
  blocks ||--o{ infrastructure : has
  blocks ||--o{ relief_requests : has
  blocks ||--o{ villages : has
  districts ||--o{ blocks : has
  flood_analyses ||--o{ flood_polygons : has
  incidents ||--o{ incident_photos : has
  incidents ||--o{ incident_verifications : has
  incidents ||--o{ relief_requests : has
  incidents ||--o{ volunteer_assignments : has
  relief_requests ||--o{ volunteer_assignments : has
  roles ||--o{ users : has
  satellite_images ||--o{ flood_analyses : has
  users ||--o{ audit_logs : has
  users ||--o{ flood_analyses : has
  users ||--o{ incident_verifications : has
  users ||--o{ incidents : has
  users ||--o{ satellite_images : has
  users ||--o{ volunteer_assignments : has
  villages ||--o{ incidents : has
  villages ||--o{ relief_requests : has
  villages ||--o{ village_impact_scores : has
```

## Flood analysis workflow
```mermaid
flowchart TD
  A[Upload GeoTIFF] --> B[Validate and read metadata]
  B --> C{Trained weights configured?}
  C -->|yes| D[Segmentation inference]
  C -->|no| E[Unavailable, or labelled demo output]
  D --> F[Mask and area estimate]
  F --> G[Save and show on map]
  E --> G
```
