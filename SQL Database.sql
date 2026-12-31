CREATE DATABASE ecovision_ai
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE ecovision_ai;
USE ecovision_ai;

-- ============================================================
-- 1. ACCOUNTS & AUDIT TABLES (from fruisense_accounts.db)
-- ============================================================

CREATE TABLE IF NOT EXISTS portal_users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(254) NOT NULL UNIQUE,
    display_name VARCHAR(100) NOT NULL,
    password_hash VARCHAR(512) NOT NULL,
    role VARCHAR(32) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at VARCHAR(40) NOT NULL,
    last_login_at VARCHAR(40) NULL,
    CHECK (role IN ('farmer', 'retailer', 'wholesaler', 'administrator')),
    CHECK (status IN ('pending', 'active', 'suspended'))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_login_attempts (
    email VARCHAR(254) PRIMARY KEY,
    failed_attempts INT NOT NULL DEFAULT 0,
    locked_until VARCHAR(40) NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_activity (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    activity_type VARCHAR(100) NOT NULL,
    fruit_type VARCHAR(64) NOT NULL DEFAULT '',
    quantity INT NOT NULL DEFAULT 0,
    notes VARCHAR(1000) NOT NULL DEFAULT '',
    created_at VARCHAR(40) NOT NULL,
    CHECK (quantity >= 0),
    INDEX idx_portal_activity_user_date (user_id, created_at DESC),
    FOREIGN KEY (user_id) REFERENCES portal_users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_audit (
    id INT AUTO_INCREMENT PRIMARY KEY,
    actor_user_id INT NULL,
    target_user_id INT NULL,
    event_type VARCHAR(100) NOT NULL,
    details VARCHAR(500) NOT NULL DEFAULT '',
    created_at VARCHAR(40) NOT NULL,
    INDEX idx_portal_audit_date (created_at DESC),
    FOREIGN KEY (actor_user_id) REFERENCES portal_users(id) ON DELETE SET NULL,
    FOREIGN KEY (target_user_id) REFERENCES portal_users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ============================================================
-- 2. AI & INVENTORY TABLES (from ecovision.db)
-- ============================================================

CREATE TABLE IF NOT EXISTS inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    item_name VARCHAR(255) NULL,
    quantity INT NOT NULL DEFAULT 0,
    last_seen DATETIME NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inventory_batches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    owner_user_id INT NULL,
    batch_code VARCHAR(64) NOT NULL UNIQUE,
    fruit_type VARCHAR(64) NOT NULL,
    quantity INT NOT NULL,
    date_received DATE NOT NULL,
    quality_grade VARCHAR(64) NULL,
    quality_notes VARCHAR(1000) NOT NULL DEFAULT '',
    quality_details_json JSON NULL,
    fresh_count INT NOT NULL DEFAULT 0,
    rotten_count INT NOT NULL DEFAULT 0,
    image_count INT NOT NULL DEFAULT 0,
    last_condition VARCHAR(64) NOT NULL DEFAULT 'Not inspected',
    storage_temperature DOUBLE NULL,
    humidity DOUBLE NULL,
    estimated_shelf_min INT NULL,
    estimated_shelf_max INT NULL,
    risk_score DOUBLE NULL,
    risk_level VARCHAR(32) NOT NULL DEFAULT 'Unassessed',
    priority_score DOUBLE NULL,
    risk_factors_json JSON NULL,
    recommended_action VARCHAR(500) NOT NULL DEFAULT 'Capture and review batch inspection images.',
    estimate_basis VARCHAR(500) NOT NULL DEFAULT 'No model inspection has been recorded.',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CHECK (quantity >= 0),
    FOREIGN KEY (owner_user_id) REFERENCES portal_users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS batch_inspections (
    id INT AUTO_INCREMENT PRIMARY KEY,
    batch_id INT NOT NULL,
    views_json JSON NOT NULL,
    detections_json JSON NOT NULL,
    quality_grade VARCHAR(64) NULL,
    quality_notes VARCHAR(1000) NOT NULL DEFAULT '',
    quality_details_json JSON NULL,
    fresh_count INT NOT NULL DEFAULT 0,
    rotten_count INT NOT NULL DEFAULT 0,
    image_count INT NOT NULL DEFAULT 0,
    inference_ms DOUBLE NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (batch_id) REFERENCES inventory_batches(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS predictions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id INT NULL,
    guest_id VARCHAR(64) NULL,
    batch_id INT NULL,
    view_label VARCHAR(64) NULL,
    filename VARCHAR(255) NULL,
    label VARCHAR(100) NULL,
    `condition` VARCHAR(32) NULL,
    confidence DOUBLE NULL,
    quality_score DOUBLE NULL,
    quality_level VARCHAR(64) NULL,
    shelf_life_min INT NULL,
    shelf_life_max INT NULL,
    waste_risk VARCHAR(32) NULL,
    waste_risk_score DOUBLE NULL,
    recommendation VARCHAR(500) NULL,
    image_path VARCHAR(500) NULL,
    FOREIGN KEY (user_id) REFERENCES portal_users(id) ON DELETE SET NULL,
    FOREIGN KEY (batch_id) REFERENCES inventory_batches(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS storage_readings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    batch_id INT NOT NULL,
    temperature DOUBLE NOT NULL,
    humidity DOUBLE NOT NULL,
    source VARCHAR(16) NOT NULL DEFAULT 'manual',
    observed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (source IN ('manual', 'sensor')),
    FOREIGN KEY (batch_id) REFERENCES inventory_batches(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS actual_waste_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    batch_id INT NOT NULL,
    quantity INT NOT NULL,
    reason VARCHAR(500) NOT NULL,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (quantity > 0),
    FOREIGN KEY (batch_id) REFERENCES inventory_batches(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Confirm all 10 tables were created:
SHOW TABLES;
USE ecovision_ai;

SELECT 'portal_users' AS table_name, COUNT(*) AS rows_count FROM portal_users
UNION ALL SELECT 'portal_audit', COUNT(*) FROM portal_audit
UNION ALL SELECT 'inventory_batches', COUNT(*) FROM inventory_batches
UNION ALL SELECT 'batch_inspections', COUNT(*) FROM batch_inspections
UNION ALL SELECT 'predictions', COUNT(*) FROM predictions
UNION ALL SELECT 'storage_readings', COUNT(*) FROM storage_readings;

SELECT id, email, display_name, role, status, created_at FROM portal_users;
SELECT id, label, `condition`, ROUND(confidence * 100, 1) AS conf_pct, ROUND(quality_score, 1) AS quality, waste_risk, timestamp
FROM predictions ORDER BY id DESC LIMIT 10;

USE ecovision_ai;
SELECT id, label, `condition`, ROUND(confidence * 100, 1) AS conf_pct, timestamp
FROM predictions ORDER BY id DESC LIMIT 5;
COMMIT;

USE ecovision_ai;
SELECT id, email, display_name, role, status FROM portal_users;
SELECT id, label, `condition`, ROUND(confidence * 100, 1) AS conf_pct, timestamp
FROM predictions ORDER BY id DESC LIMIT 10;