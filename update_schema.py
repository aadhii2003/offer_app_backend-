import mysql.connector
from dotenv import load_dotenv
import os

load_dotenv()

try:
    # Connect to database
    conn = mysql.connector.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        user=os.getenv('DB_USER', 'root'),
        password=os.getenv('DB_PASSWORD', ''),
        database=os.getenv('DB_NAME', 'd4d_db')
    )

    cursor = conn.cursor()

    # Create countries table
    try:
        cursor.execute("""CREATE TABLE IF NOT EXISTS countries (
            id INT AUTO_INCREMENT PRIMARY KEY, 
            name VARCHAR(100) UNIQUE NOT NULL, 
            code VARCHAR(10)
        )""")
        print('Successfully created countries table')
    except mysql.connector.Error as e:
        print(f'Error creating countries table: {e}')

    # Create cities table
    try:
        cursor.execute("""CREATE TABLE IF NOT EXISTS cities (
            id INT AUTO_INCREMENT PRIMARY KEY, 
            name VARCHAR(100) NOT NULL, 
            country_id INT NOT NULL, 
            state VARCHAR(100),
            FOREIGN KEY (country_id) REFERENCES countries(id)
        )""")
        print('Successfully created cities table')
    except mysql.connector.Error as e:
        print(f'Error creating cities table: {e}')

    # Add country_id and city_id columns to companies table
    try:
        cursor.execute("ALTER TABLE companies ADD COLUMN country_id INT NULL AFTER country, ADD COLUMN city_id INT NULL AFTER country_id")
        print('Successfully added country_id and city_id to companies table')
    except mysql.connector.Error as e:
        if e.errno == 1060:  # Duplicate column
            print('Columns country_id and city_id already exist in companies table')
        elif e.errno == 1061:  # Duplicate key
            print('Columns country_id and city_id already exist in companies table')
        else:
            print(f'Error adding columns to companies: {e}')

    # Add country_id and city_id columns to branches table
    try:
        cursor.execute("ALTER TABLE branches ADD COLUMN country_id INT NULL AFTER city, ADD COLUMN city_id INT NULL AFTER country_id")
        print('Successfully added country_id and city_id to branches table')
    except mysql.connector.Error as e:
        if e.errno == 1060:  # Duplicate column
            print('Columns country_id and city_id already exist in branches table')
        elif e.errno == 1061:  # Duplicate key
            print('Columns country_id and city_id already exist in branches table')
        else:
            print(f'Error adding columns to branches: {e}')

    conn.commit()
    conn.close()
    print('Database schema updated successfully!')

except Exception as e:
    print(f"Error connecting to database: {e}")
    print("Make sure your .env file has the correct database credentials")