# LinkHub relational schema

This entity-relationship diagram reflects the SQLAlchemy models and current
Alembic schema. `organization_id` on clicks is an explicit tenant key used for
analytics queries in addition to the click's URL reference.

```mermaid
erDiagram
    USERS {
        UUID id PK
        VARCHAR_255 email UK
        VARCHAR_255 hashed_password
        VARCHAR_255 full_name
        BOOLEAN is_active
        BOOLEAN is_platform_admin
        BOOLEAN is_email_verified
        INTEGER auth_version
        VARCHAR_1024 avatar_url
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    ORGANIZATIONS {
        UUID id PK
        VARCHAR_255 name
        VARCHAR_255 slug UK
        UUID owner_user_id FK
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    ORGANIZATION_MEMBERS {
        UUID id PK
        UUID organization_id FK
        UUID user_id FK
        organization_role role
        TIMESTAMP joined_at
    }

    ORGANIZATION_INVITES {
        UUID id PK
        UUID organization_id FK
        VARCHAR_255 invited_email
        organization_role role
        UUID invited_by_user_id FK
        VARCHAR_128 token_hash UK
        TIMESTAMP expires_at
        TIMESTAMP accepted_at
        TIMESTAMP revoked_at
        TIMESTAMP created_at
    }

    URLS {
        UUID id PK
        UUID organization_id FK
        UUID owner_user_id FK
        TEXT original_url
        VARCHAR_64 short_code UK
        VARCHAR_64 custom_alias UK
        VARCHAR_255 title
        TIMESTAMP expires_at
        TIMESTAMP expiration_notified_at
        BOOLEAN one_time
        VARCHAR_255 password_hash
        INTEGER click_limit
        BOOLEAN is_private
        BOOLEAN is_archived
        TIMESTAMP archived_at
        BOOLEAN is_deleted
        TIMESTAMP deleted_at
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    CLICKS {
        UUID id PK
        UUID url_id FK
        UUID organization_id FK
        VARCHAR_64 visitor_key
        VARCHAR_64 ip_address
        VARCHAR_512 user_agent
        VARCHAR_1024 referrer
        VARCHAR_128 browser
        VARCHAR_128 os
        VARCHAR_128 device
        VARCHAR_64 country
        VARCHAR_64 city
        TIMESTAMP created_at
    }

    REFRESH_TOKENS {
        UUID id PK
        UUID user_id FK
        VARCHAR_128 token_hash
        TIMESTAMP expires_at
        BOOLEAN revoked
        UUID replaced_by
        TIMESTAMP created_at
        TIMESTAMP last_used_at
    }

    PASSWORD_RESET_TOKENS {
        UUID id PK
        UUID user_id FK
        VARCHAR_128 token_hash UK
        TIMESTAMP expires_at
        TIMESTAMP consumed_at
        TIMESTAMP created_at
    }

    API_KEYS {
        UUID id PK
        UUID user_id FK
        UUID organization_id FK
        VARCHAR_128 name
        VARCHAR_16 key_prefix
        VARCHAR_128 key_hash UK
        BOOLEAN is_active
        TIMESTAMP last_used_at
        INTEGER usage_count
        TIMESTAMP created_at
        TIMESTAMP revoked_at
    }

    AUDIT_LOGS {
        UUID id PK
        UUID actor_user_id FK
        VARCHAR_128 action
        VARCHAR_64 resource_type
        VARCHAR_128 resource_id
        VARCHAR_64 ip_address
        JSON details
        TIMESTAMP created_at
    }

    USERS ||--o{ ORGANIZATIONS : owns
    USERS ||--o{ ORGANIZATION_MEMBERS : joins
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : contains
    ORGANIZATIONS ||--o{ ORGANIZATION_INVITES : has
    USERS o|--o{ ORGANIZATION_INVITES : invites
    ORGANIZATIONS ||--o{ URLS : contains
    USERS ||--o{ URLS : owns
    URLS ||--o{ CLICKS : receives
    ORGANIZATIONS ||--o{ CLICKS : scopes
    USERS ||--o{ REFRESH_TOKENS : has
    USERS ||--o{ PASSWORD_RESET_TOKENS : has
    USERS ||--o{ API_KEYS : creates
    ORGANIZATIONS o|--o{ API_KEYS : scopes
    USERS o|--o{ AUDIT_LOGS : acts
```

Organization membership is unique on `(organization_id, user_id)`. URL short
codes and custom aliases are unique among non-deleted links. `refresh_tokens
.replaced_by` records the replacement token UUID but is not a database foreign
key in the current model.
