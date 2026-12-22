# SuruScraper

SuruScraper is a wishlist & databasing service for customers of Suruga-ya and Suruga-ya.jp. It allows for autonomous monitoring and reporting of stock status for items on the Suruga-ya platform. Some features of this software include: last time spotted in stock, last reported price, instantaneous notifications for PC and mobile, and more. 

## Features
* Autonomous item scraping from suruga-ya and suruga-ya.jp
* Persistent private database 
* Web accessible
* Browser push notifications
* Customizable intervals


## How to Setup

1. Install backend deps: `pip install -r requirements.txt`
2. Initialize the database with `flask --app server init-db`
3. Build the frontend: `cd frontend && npm install && npm run build`
4. Launch the app with `python -m server.app` (serves the UI and API on http://localhost:5000 and runs the scrape schedule)

For frontend development, run Flask as above and `npm run dev` in `frontend/`; Vite proxies `/api` to Flask.

## Tools
* Python 3.14
* BeautifulSoup4
* SQLite
* Flask
* React + Tailwind CSS (Vite)
* Docker