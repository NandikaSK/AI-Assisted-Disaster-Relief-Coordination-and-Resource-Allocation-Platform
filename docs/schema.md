# Database schema

The application has 21 tables. Alembic also maintains its own revision table. The schema below reflects the SQLAlchemy metadata at migration head `d13000000001`. PostgreSQL is the deployment backend. SQLite uses enabled foreign-key enforcement.

A user can submit many reports. Each request can have many status changes, priority reviews, volunteer assignments, resource allocations, needs and duplicate comparisons. The assignment and allocation tables join requests to volunteers and inventory lots respectively.

## Phase 13 relationships

An optional indexed `emergency_requests.incident_id` references `disaster_incidents.id`. Incident updates hold immutable assessment snapshots, including source, review status and responsible user. Needs describe additional incident supplies or staffing positions. A request-scoped supply need also retains the request code for contribution history. Pledges link to owned stock and optionally a request allocation. Duties link volunteers to staffing positions and retain the approving authority and private qualification reference. Inventory supports first-aid kits, hygiene supplies, baby supplies, sanitary products and other specified items.

## Tables

| Table | Purpose |
| --- | --- |
| `disaster_incidents` | Authority-managed incident, public area, verification, operational status, source and update time. |
| `incident_updates` | Attributed incident events and cumulative human impact snapshots. |
| `incident_needs` | Additional supply or staffing targets and request-specific pledge references. |
| `incident_pledges` | Idempotent, contributor-owned stock commitments and delivery state. |
| `incident_duties` | Volunteer interest, approval, private qualification reference and progress by staffing target. |
| `users` | Identity and role. Each account can own reports, lots, notices and review decisions. |
| `donors` | Optional contributor profile linked one-to-one to an account. Inventory is owned through the user. |
| `emergency_requests` | The central report. A guest has no submitting account. Voice-only intake permits unknown details. A UUID-like public request code is separate from the internal key. |
| `ngos` | Optional organization profile linked one-to-one to the representative account. |
| `volunteers` | One profile per user. Stores offered skills, equipment, availability and assignment capacity. |
| `duplicate_flags` | Stores candidate pairs, evidence and authority decisions. Snapshots of removed report codes preserve review history. |
| `priority_reviews` | Human decision log associated with a report and reviewer. The report retains its original recommendation. |
| `request_status_history` | Ordered transition log including the actor, timestamp and decision reason. Guest or system actions may have no user. |
| `resource_needs` | Coordinator-specified quantities by request, category and specification, supplementing intake quantities. |
| `resources` | Inventory lots tied to a contributor, with unit, storage location, total stock and available balance. |
| `sync_receipts` | Client submission key and payload fingerprint used to recognize retries, including after removal of the request. |
| `volunteer_assignments` | Associates a volunteer and a request, with ranked reasons, decision and response state. |
| `allocation_events` | Stock movement ledger containing the request code and resulting balance. This ledger can survive report removal. |
| `assignment_events` | Timestamped progress and decision history for each assignment. |
| `resource_allocations` | Associates an inventory lot with a request and captures quantity, confirmation and fulfillment state. |
| `notifications` | Individual inbox entries scoped to the recipient and, where applicable, a report, assignment or allocation. |

## `users`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `full_name` | VARCHAR(120) | yes |  |
| `email` | VARCHAR(255) | yes |  |
| `phone` | VARCHAR(20) | yes |  |
| `password_hash` | VARCHAR(255) | yes |  |
| `role` | VARCHAR(30) | yes |  |
| `is_active` | BOOLEAN | yes |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Unique index on `email`.
- Unique index on `phone`.
- Index on `role`.
- Check `role IN ('affected_person', 'volunteer', 'ngo', 'donor', 'authority', 'admin')`.

## `donors`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `user_id` | INTEGER | yes | users.id (on delete CASCADE) |
| `donor_type` | VARCHAR(30) | yes |  |
| `organization_name` | VARCHAR(180) | no |  |
| `district` | VARCHAR(80) | no |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `district`.
- Unique index on `user_id`.
- Check `donor_type IN ('individual', 'organization')`.

## `emergency_requests`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `incident_id` | INTEGER | no | disaster_incidents.id (indexed) |
| `id` | INTEGER | yes | PK |
| `request_code` | VARCHAR(32) | yes |  |
| `client_request_id` | VARCHAR(64) | no |  |
| `voice_filename` | VARCHAR(48) | no |  |
| `voice_only` | BOOLEAN | yes |  |
| `duplicate_of_id` | INTEGER | no | emergency_requests.id |
| `submitted_by_id` | INTEGER | no | users.id |
| `affected_user_id` | INTEGER | no | users.id |
| `affected_person_name` | VARCHAR(120) | no |  |
| `contact_number` | VARCHAR(20) | no |  |
| `disaster_type` | VARCHAR(80) | no |  |
| `description` | TEXT | no |  |
| `district` | VARCHAR(80) | no |  |
| `location_description` | VARCHAR(255) | no |  |
| `accessibility` | VARCHAR(16) | yes |  |
| `latitude` | NUMERIC(9, 6) | no |  |
| `longitude` | NUMERIC(9, 6) | no |  |
| `people_affected` | INTEGER | no |  |
| `children_count` | INTEGER | no |  |
| `elderly_count` | INTEGER | no |  |
| `has_medical_emergency` | BOOLEAN | no |  |
| `people_trapped` | BOOLEAN | no |  |
| `trapped_count` | INTEGER | no |  |
| `other_vulnerable_count` | INTEGER | no |  |
| `assistance_quantities` | JSON | no |  |
| `reported_severity` | VARCHAR(20) | no |  |
| `required_assistance` | TEXT | no |  |
| `food_required` | BOOLEAN | no |  |
| `water_required` | BOOLEAN | no |  |
| `medical_required` | BOOLEAN | no |  |
| `shelter_required` | BOOLEAN | no |  |
| `rescue_required` | BOOLEAN | no |  |
| `image_filename` | VARCHAR(255) | no |  |
| `status` | VARCHAR(30) | yes |  |
| `recommended_priority` | VARCHAR(20) | no |  |
| `final_priority` | VARCHAR(20) | no |  |
| `priority_source` | VARCHAR(50) | no |  |
| `priority_overridden_by_id` | INTEGER | no | users.id |
| `priority_reviewed_at` | DATETIME | no |  |
| `submitted_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `affected_user_id`.
- Unique index on `client_request_id`.
- Index on `contact_number`.
- Index on `disaster_type`.
- Index on `district`.
- Index on `duplicate_of_id`.
- Index on `final_priority`.
- Index on `recommended_priority`.
- Unique index on `request_code`.
- Index on `status`.
- Index on `submitted_at`.
- Index on `submitted_by_id`.
- Index on `district, status`.
- Index on `final_priority, status`.
- Check `children_count >= 0`.
- Check `elderly_count >= 0`.
- Check `final_priority IN ('critical', 'high', 'medium', 'low')`.
- Check `(voice_only AND voice_filename IS NOT NULL) OR (NOT voice_only AND affected_person_name IS NOT NULL AND contact_number IS NOT NULL AND disaster_type IS NOT NULL AND description IS NOT NULL AND district IS NOT NULL AND location_description IS NOT NULL AND people_affected IS NOT NULL AND children_count IS NOT NULL AND elderly_count IS NOT NULL AND has_medical_emergency IS NOT NULL AND people_trapped IS NOT NULL AND reported_severity IS NOT NULL AND required_assistance IS NOT NULL AND food_required IS NOT NULL AND water_required IS NOT NULL AND medical_required IS NOT NULL AND shelter_required IS NOT NULL AND rescue_required IS NOT NULL)`.
- Check `latitude BETWEEN -90 AND 90`.
- Check `longitude BETWEEN -180 AND 180`.
- Check `people_affected > 0`.
- Check `recommended_priority IN ('critical', 'high', 'medium', 'low')`.
- Check `status IN ('submitted', 'priority_assigned', 'under_verification', 'verified', 'assigned', 'in_progress', 'completed', 'rejected')`.

## `ngos`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `user_id` | INTEGER | yes | users.id (on delete CASCADE) |
| `organization_name` | VARCHAR(180) | yes |  |
| `registration_number` | VARCHAR(80) | no |  |
| `district` | VARCHAR(80) | yes |  |
| `address` | VARCHAR(255) | no |  |
| `latitude` | NUMERIC(9, 6) | no |  |
| `longitude` | NUMERIC(9, 6) | no |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `district`.
- Unique index on `organization_name`.
- Unique index on `user_id`.
- Unique combination `registration_number`.
- Check `latitude BETWEEN -90 AND 90`.
- Check `longitude BETWEEN -180 AND 180`.

## `volunteers`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `user_id` | INTEGER | yes | users.id (on delete CASCADE) |
| `district` | VARCHAR(80) | no |  |
| `location_description` | VARCHAR(255) | no |  |
| `latitude` | NUMERIC(9, 6) | no |  |
| `longitude` | NUMERIC(9, 6) | no |  |
| `skills` | JSON | yes |  |
| `experience_years` | INTEGER | yes |  |
| `is_available` | BOOLEAN | yes |  |
| `vehicle_information` | VARCHAR(255) | no |  |
| `equipment` | JSON | yes |  |
| `assistance_categories` | JSON | yes |  |
| `workload_limit` | INTEGER | yes |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `district`.
- Index on `district, is_available`.
- Index on `is_available`.
- Unique index on `user_id`.
- Check `experience_years >= 0`.
- Check `latitude BETWEEN -90 AND 90`.
- Check `longitude BETWEEN -180 AND 180`.
- Check `workload_limit > 0`.

## `duplicate_flags`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_id` | INTEGER | no | emergency_requests.id (on delete CASCADE) |
| `possible_duplicate_id` | INTEGER | no | emergency_requests.id (on delete CASCADE) |
| `removed_request_code` | VARCHAR(32) | no |  |
| `removed_earlier_code` | VARCHAR(32) | no |  |
| `files_to_remove` | JSON | no |  |
| `similarity_score` | NUMERIC(5, 4) | yes |  |
| `similarity_reasons` | JSON | yes |  |
| `status` | VARCHAR(20) | yes |  |
| `reviewed_by_id` | INTEGER | no | users.id |
| `review_note` | TEXT | no |  |
| `reviewed_at` | DATETIME | no |  |
| `created_at` | DATETIME | yes |  |

- Index on `possible_duplicate_id`.
- Index on `request_id`.
- Index on `reviewed_by_id`.
- Index on `status`.
- Check `request_id != possible_duplicate_id`.
- Check `similarity_score >= 0 AND similarity_score <= 1`.
- Check `status IN ('pending', 'confirmed', 'dismissed')`.
- Unique combination `request_id, possible_duplicate_id`.

## `priority_reviews`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_id` | INTEGER | yes | emergency_requests.id (on delete CASCADE) |
| `reviewer_id` | INTEGER | yes | users.id |
| `priority` | VARCHAR(20) | yes |  |
| `reviewed_at` | DATETIME | yes |  |

- Index on `request_id`.
- Check `priority IN ('critical', 'high', 'medium', 'low')`.

## `request_status_history`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_id` | INTEGER | yes | emergency_requests.id (on delete CASCADE) |
| `previous_status` | VARCHAR(30) | no |  |
| `new_status` | VARCHAR(30) | yes |  |
| `note` | TEXT | no |  |
| `changed_by_id` | INTEGER | no | users.id |
| `changed_at` | DATETIME | yes |  |

- Index on `changed_at`.
- Index on `changed_by_id`.
- Index on `request_id`.
- Check `new_status IN ('submitted', 'priority_assigned', 'under_verification', 'verified', 'assigned', 'in_progress', 'completed', 'rejected')`.
- Check `previous_status IS NULL OR previous_status IN ('submitted', 'priority_assigned', 'under_verification', 'verified', 'assigned', 'in_progress', 'completed', 'rejected')`.

## `resource_needs`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_id` | INTEGER | yes | emergency_requests.id (on delete CASCADE) |
| `resource_type` | VARCHAR(40) | yes |  |
| `specification` | VARCHAR(160) | yes |  |
| `quantity` | NUMERIC(12, 2) | yes |  |
| `updated_by_id` | INTEGER | yes | users.id |
| `updated_at` | DATETIME | yes |  |

- Index on `request_id`.
- Check `quantity >= 0`.
- Check `resource_type IN ('food', 'drinking_water', 'medicines', 'blankets', 'clothes', 'rescue_equipment', 'shelter_materials', 'transportation', 'first_aid', 'hygiene', 'baby_supplies', 'sanitary', 'other')`.
- Unique combination `request_id, resource_type, specification`.

## `resources`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `resource_code` | VARCHAR(32) | yes |  |
| `resource_type` | VARCHAR(40) | yes |  |
| `quantity` | NUMERIC(12, 2) | yes |  |
| `available_quantity` | NUMERIC(12, 2) | yes |  |
| `unit` | VARCHAR(30) | yes |  |
| `specification` | VARCHAR(160) | yes |  |
| `low_stock_threshold` | NUMERIC(12, 2) | yes |  |
| `version` | INTEGER | yes |  |
| `storage_location` | VARCHAR(255) | yes |  |
| `district` | VARCHAR(80) | yes |  |
| `latitude` | NUMERIC(9, 6) | no |  |
| `longitude` | NUMERIC(9, 6) | no |  |
| `contributor_id` | INTEGER | yes | users.id |
| `ngo_id` | INTEGER | no | ngos.id |
| `availability_status` | VARCHAR(20) | yes |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `availability_status`.
- Index on `contributor_id`.
- Index on `district`.
- Index on `district, resource_type, availability_status`.
- Index on `ngo_id`.
- Unique index on `resource_code`.
- Index on `resource_type`.
- Check `available_quantity <= quantity`.
- Check `available_quantity >= 0`.
- Check `latitude BETWEEN -90 AND 90`.
- Check `longitude BETWEEN -180 AND 180`.
- Check `quantity >= 0`.
- Check `availability_status IN ('available', 'low_stock', 'unavailable', 'inactive')`.
- Check `resource_type IN ('food', 'drinking_water', 'medicines', 'blankets', 'clothes', 'rescue_equipment', 'shelter_materials', 'transportation', 'first_aid', 'hygiene', 'baby_supplies', 'sanitary', 'other')`.

## `sync_receipts`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `client_id` | VARCHAR(36) | yes | PK |
| `payload_digest` | VARCHAR(64) | yes |  |
| `request_id` | INTEGER | no | emergency_requests.id (on delete SET NULL) |

- Unique combination `request_id`.

## `volunteer_assignments`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_id` | INTEGER | yes | emergency_requests.id (on delete CASCADE) |
| `volunteer_id` | INTEGER | yes | volunteers.id (on delete CASCADE) |
| `recommendation_score` | NUMERIC(6, 3) | no |  |
| `recommendation_reasons` | JSON | yes |  |
| `status` | VARCHAR(20) | yes |  |
| `approved_by_id` | INTEGER | no | users.id |
| `approved_at` | DATETIME | no |  |
| `accepted_at` | DATETIME | no |  |
| `progress_note` | TEXT | no |  |
| `completed_at` | DATETIME | no |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `volunteer_id, status`.
- Index on `approved_by_id`.
- Index on `request_id`.
- Index on `status`.
- Index on `volunteer_id`.
- Check `recommendation_score IS NULL OR recommendation_score >= 0`.
- Check `status IN ('recommended', 'approved', 'accepted', 'declined', 'in_progress', 'completed', 'cancelled')`.
- Unique combination `request_id, volunteer_id`.

## `allocation_events`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_code` | VARCHAR(32) | yes |  |
| `resource_id` | INTEGER | yes | resources.id |
| `actor_id` | INTEGER | yes | users.id |
| `action` | VARCHAR(24) | yes |  |
| `quantity` | NUMERIC(12, 2) | yes |  |
| `balance_after` | NUMERIC(12, 2) | yes |  |
| `operation_key` | VARCHAR(32) | yes |  |
| `created_at` | DATETIME | yes |  |

- Index on `request_code`.
- Index on `resource_id`.
- Unique combination `operation_key`.
- Check `action IN ('confirmed', 'released')`.
- Check `quantity > 0 AND balance_after >= 0`.

## `assignment_events`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `assignment_id` | INTEGER | yes | volunteer_assignments.id (on delete CASCADE) |
| `actor_id` | INTEGER | no | users.id |
| `status` | VARCHAR(20) | yes |  |
| `note` | VARCHAR(1000) | no |  |
| `created_at` | DATETIME | yes |  |

- Index on `assignment_id`.

## `resource_allocations`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `request_id` | INTEGER | yes | emergency_requests.id (on delete CASCADE) |
| `resource_id` | INTEGER | yes | resources.id |
| `requested_quantity` | NUMERIC(12, 2) | yes |  |
| `allocated_quantity` | NUMERIC(12, 2) | yes |  |
| `recommendation_score` | NUMERIC(6, 3) | no |  |
| `status` | VARCHAR(20) | yes |  |
| `confirmed_by_id` | INTEGER | no | users.id |
| `confirmed_at` | DATETIME | no |  |
| `note` | TEXT | no |  |
| `created_at` | DATETIME | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on `request_id, status`.
- Index on `confirmed_by_id`.
- Index on `request_id`.
- Index on `resource_id`.
- Index on `status`.
- Check `allocated_quantity > 0`.
- Check `requested_quantity > 0`.
- Check `recommendation_score IS NULL OR recommendation_score >= 0`.
- Check `status IN ('recommended', 'reserved', 'confirmed', 'cancelled', 'fulfilled')`.
- Unique combination `request_id, resource_id`.

## `notifications`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `recipient_id` | INTEGER | yes | users.id (on delete CASCADE) |
| `notification_type` | VARCHAR(50) | yes |  |
| `message` | VARCHAR(500) | yes |  |
| `request_id` | INTEGER | no | emergency_requests.id (on delete SET NULL) |
| `assignment_id` | INTEGER | no | volunteer_assignments.id (on delete SET NULL) |
| `allocation_id` | INTEGER | no | resource_allocations.id (on delete SET NULL) |
| `is_read` | BOOLEAN | yes |  |
| `created_at` | DATETIME | yes |  |
| `read_at` | DATETIME | no |  |

- Index on `allocation_id`.
- Index on `assignment_id`.
- Index on `created_at`.
- Index on `is_read`.
- Index on `notification_type`.
- Index on `recipient_id`.
- Index on `recipient_id, is_read, created_at`.
- Index on `request_id`.

## `disaster_incidents`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `name` | VARCHAR(140) | yes |  |
| `disaster_type` | VARCHAR(60) | yes |  |
| `district` | VARCHAR(80) | yes |  |
| `location` | VARCHAR(160) | yes |  |
| `latitude` | NUMERIC(9, 6) | no |  |
| `longitude` | NUMERIC(9, 6) | no |  |
| `description` | TEXT | yes |  |
| `situation` | TEXT | yes |  |
| `accessibility` | VARCHAR(180) | yes |  |
| `reported_at` | DATETIME | yes |  |
| `severity` | VARCHAR(12) | yes |  |
| `verified` | BOOLEAN | yes |  |
| `status` | VARCHAR(20) | yes |  |
| `authority_id` | INTEGER | yes | users.id |
| `verified_by_id` | INTEGER | no | users.id |
| `verified_at` | DATETIME | no |  |
| `source` | VARCHAR(200) | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on district.
- Index on verified.
- Check `severity IN ('critical','high','medium','low')`.
- Check `status IN ('active','monitoring','resolved')`.
- Check `(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)`.

## `incident_updates`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `incident_id` | INTEGER | yes | disaster_incidents.id |
| `actor_id` | INTEGER | yes | users.id |
| `message` | VARCHAR(180) | yes |  |
| `impact` | JSON | no |  |
| `confidence` | VARCHAR(12) | no |  |
| `source` | VARCHAR(200) | no |  |
| `created_at` | DATETIME | yes |  |

- Index on incident_id.

## `incident_needs`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `incident_id` | INTEGER | yes | disaster_incidents.id |
| `request_code` | VARCHAR(32) | yes |  |
| `kind` | VARCHAR(12) | yes |  |
| `category` | VARCHAR(60) | yes |  |
| `specification` | VARCHAR(160) | yes |  |
| `quantity` | NUMERIC(12, 2) | yes |  |
| `urgency` | VARCHAR(12) | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on incident_id.
- Check `quantity >= 0`.
- Unique combination of incident_id, kind, category, specification, request_code.

## `incident_pledges`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `need_id` | INTEGER | yes | incident_needs.id |
| `allocation_id` | INTEGER | no | resource_allocations.id |
| `stock_id` | INTEGER | yes | resources.id |
| `owner_id` | INTEGER | yes | users.id |
| `submission_key` | VARCHAR(32) | yes |  |
| `quantity` | NUMERIC(12, 2) | yes |  |
| `status` | VARCHAR(16) | yes |  |
| `updated_at` | DATETIME | yes |  |

- Index on allocation_id.
- Index on need_id.
- Index on owner_id.
- Check `quantity > 0`.
- Check `status IN ('pledged','allocated','delivered','declined')`.
- Unique combination of submission_key.

## `incident_duties`

| Column | Type | Required | Key or reference |
| --- | --- | --- | --- |
| `id` | INTEGER | yes | PK |
| `need_id` | INTEGER | yes | incident_needs.id |
| `volunteer_id` | INTEGER | yes | volunteers.id |
| `status` | VARCHAR(16) | yes |  |
| `approved_by_id` | INTEGER | no | users.id |
| `qualification_evidence` | VARCHAR(200) | no |  |
| `updated_at` | DATETIME | yes |  |

- Index on need_id.
- Index on volunteer_id.
- Check `status IN ('interested','approved','accepted','declined','in_progress','completed','cancelled')`.
- Unique combination of need_id, volunteer_id.
