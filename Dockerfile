# Use the official Playwright Python image which includes all browser dependencies
FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

# Set working directory
WORKDIR /app

# Copy requirements or just the script if no requirements.txt exists
COPY wishlist_tracker.py .
# Since we know the dependencies from previous steps:
RUN pip install playwright-stealth beautifulsoup4 PyYAML jinja2 python-dateutil playwright

# Pre-install the chromium browser
RUN playwright install chromium

# Expose the server port
EXPOSE 8000

# Default command to start the server
# Use --serve by default so the web interface is available
CMD ["python", "wishlist_tracker.py", "--serve", "--port", "8000"]
