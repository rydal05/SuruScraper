-- Note: db.init_db splits this file on semicolons, so never put one inside a comment or string.
DROP TABLE IF EXISTS wishlist;
DROP TABLE IF EXISTS user;
DROP TABLE IF EXISTS history_wishlist;
DROP TABLE IF EXISTS stats_wishlist;

CREATE TABLE user (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	username TEXT UNIQUE NOT NULL,
	password TEXT NOT NULL
);

CREATE TABLE wishlist (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	SuruID TEXT NOT NULL DEFAULT "N/A",
	url TEXT UNIQUE NOT NULL,
	name TEXT NOT NULL DEFAULT "N/A",
	price INTEGER, -- last scraped price, NULL until the first successful scrape
	availability TEXT, -- schema.org availability URL from the last scrape (e.g. .../InStock)
	dateLastSeen TEXT NOT NULL DEFAULT "N/A", -- date (%m/%d/%Y) last seen in stock
	timeLastSeen TEXT NOT NULL DEFAULT "N/A", -- time (%H:%M) last seen in stock
	lastChecked TEXT, -- when the scraper last read this page successfully (%m/%d/%Y %H:%M)
	cleaned BOOLEAN NOT NULL DEFAULT 0 CHECK (cleaned IN (0, 1)),
	visible BOOLEAN NOT NULL DEFAULT 1 CHECK (visible IN (0, 1))
);

CREATE TABLE history_wishlist (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	SuruID TEXT NOT NULL,
	wishlist_id INTEGER NOT NULL,
	price TEXT NOT NULL,
	availability TEXT,
	seen_datetime TEXT NOT NULL, -- one row per successful scrape that found a price
	FOREIGN KEY (wishlist_id) REFERENCES wishlist (id)
);

CREATE TABLE stats_wishlist (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	SuruID TEXT NOT NULL,
	wishlist_id INTEGER NOT NULL,
	iteration_count INTEGER NOT NULL DEFAULT 0,
	price_history TEXT NOT NULL DEFAULT "",
	FOREIGN KEY (wishlist_id) references wishlist (id)
);