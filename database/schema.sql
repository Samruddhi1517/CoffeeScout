CREATE DATABASE IF NOT EXISTS coffeescout
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE coffeescout;

CREATE TABLE IF NOT EXISTS users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('user','admin') NOT NULL DEFAULT 'user',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS coffee_shops (
  shop_id INT AUTO_INCREMENT PRIMARY KEY,
  shop_name VARCHAR(150) NOT NULL,
  description TEXT,
  address VARCHAR(255) NOT NULL,
  area VARCHAR(100),
  city VARCHAR(100) NOT NULL,
  latitude DECIMAL(10,7),
  longitude DECIMAL(10,7),
  price_range ENUM('Budget','Moderate','Premium'),
  noise_level ENUM('Quiet','Moderate','Loud') DEFAULT 'Moderate',
  average_rating DECIMAL(2,1) NOT NULL DEFAULT 0.0,
  image_url VARCHAR(500),
  is_verified BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_shop_city (city),
  INDEX idx_shop_verified (is_verified)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS shop_facilities (
  facility_id INT AUTO_INCREMENT PRIMARY KEY,
  shop_id INT NOT NULL UNIQUE,
  wifi BOOLEAN NOT NULL DEFAULT FALSE,
  charging_outlets BOOLEAN NOT NULL DEFAULT FALSE,
  indoor_seating BOOLEAN NOT NULL DEFAULT FALSE,
  outdoor_seating BOOLEAN NOT NULL DEFAULT FALSE,
  work_friendly BOOLEAN NOT NULL DEFAULT FALSE,
  FOREIGN KEY (shop_id) REFERENCES coffee_shops(shop_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_preferences (
  preference_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL UNIQUE,
  preferred_budget ENUM('Budget','Moderate','Premium'),
  preferred_noise ENUM('Quiet','Moderate','Loud'),
  wifi_required BOOLEAN NOT NULL DEFAULT FALSE,
  charging_required BOOLEAN NOT NULL DEFAULT FALSE,
  preferred_seating ENUM('Indoor','Outdoor','Either') DEFAULT 'Either',
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reviews (
  review_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  shop_id INT NOT NULL,
  rating TINYINT NOT NULL,
  comment TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT chk_review_rating CHECK (rating BETWEEN 1 AND 5),
  UNIQUE KEY uq_user_shop_review (user_id, shop_id),
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (shop_id) REFERENCES coffee_shops(shop_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS favourites (
  favourite_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  shop_id INT NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_shop_favourite (user_id, shop_id),
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (shop_id) REFERENCES coffee_shops(shop_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS submissions (
  submission_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  shop_name VARCHAR(150) NOT NULL,
  address VARCHAR(255) NOT NULL,
  city VARCHAR(100) NOT NULL,
  description TEXT,
  status ENUM('Pending','Approved','Rejected') NOT NULL DEFAULT 'Pending',
  submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;
