-- SkillSwap simple schema (MySQL 8)

DROP DATABASE IF EXISTS skillswap;
CREATE DATABASE skillswap CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE skillswap;

CREATE TABLE users (
    id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
    name          VARCHAR(100) NOT NULL,
    email         VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('student', 'admin') NOT NULL DEFAULT 'student',
    status        ENUM('active', 'suspended') NOT NULL DEFAULT 'active',
    college       VARCHAR(150) NULL,
    bio           TEXT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
) ENGINE=InnoDB;

CREATE TABLE skills (
    id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED NOT NULL,
    skill_name  VARCHAR(100) NOT NULL,
    category    VARCHAR(50) NOT NULL,
    skill_type  ENUM('teach', 'learn') NOT NULL,
    description TEXT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE swap_requests (
    id                 INT UNSIGNED NOT NULL AUTO_INCREMENT,
    requester_id       INT UNSIGNED NOT NULL,
    receiver_id        INT UNSIGNED NOT NULL,
    offered_skill_id   INT UNSIGNED NOT NULL,
    requested_skill_id INT UNSIGNED NOT NULL,
    status             ENUM('pending', 'accepted', 'rejected', 'completed') NOT NULL DEFAULT 'pending',
    created_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    FOREIGN KEY (requester_id)       REFERENCES users (id)  ON DELETE CASCADE,
    FOREIGN KEY (receiver_id)        REFERENCES users (id)  ON DELETE CASCADE,
    FOREIGN KEY (offered_skill_id)   REFERENCES skills (id) ON DELETE CASCADE,
    FOREIGN KEY (requested_skill_id) REFERENCES skills (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE messages (
    id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
    swap_id      INT UNSIGNED NOT NULL,
    sender_id    INT UNSIGNED NOT NULL,
    message_text TEXT NOT NULL,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    FOREIGN KEY (swap_id)   REFERENCES swap_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users (id)         ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE reviews (
    id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    swap_id     INT UNSIGNED NOT NULL,
    reviewer_id INT UNSIGNED NOT NULL,
    reviewee_id INT UNSIGNED NOT NULL,
    rating      TINYINT UNSIGNED NOT NULL,
    comment     TEXT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_review_once_per_swap (swap_id, reviewer_id),
    FOREIGN KEY (swap_id)     REFERENCES swap_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (reviewer_id) REFERENCES users (id)         ON DELETE CASCADE,
    FOREIGN KEY (reviewee_id) REFERENCES users (id)         ON DELETE CASCADE
) ENGINE=InnoDB;