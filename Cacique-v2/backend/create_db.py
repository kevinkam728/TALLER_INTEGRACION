import psycopg2

# Try to connect as postgres user to create database and user
# Try different connection methods
conn = None
for conn_str in [
    'postgresql://postgres@localhost:5432/postgres',
    'postgresql://postgres:postgres@localhost:5432/postgres',
    'postgresql://postgres:admin@localhost:5432/postgres',
    'postgresql://postgres:1234@localhost:5432/postgres',
]:
    try:
        conn = psycopg2.connect(conn_str)
        break
    except:
        continue

if conn is None:
    print("Could not connect to PostgreSQL. Please ensure PostgreSQL is running and accessible.")
    exit(1)

conn.autocommit = True
cur = conn.cursor()

try:
    # Create user
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname='cacique'")
    if not cur.fetchone():
        cur.execute("CREATE USER cacique WITH PASSWORD 'cacique'")
        print('User cacique created')
    else:
        print('User cacique already exists')
    # Create database
    cur.execute("SELECT 1 FROM pg_database WHERE datname='cacique_v2'")
    if not cur.fetchone():
        cur.execute('CREATE DATABASE cacique_v2 OWNER cacique')
        print('Database cacique_v2 created')
    else:
        print('Database cacique_v2 already exists')
    cur.close()
    conn.close()
except Exception as e:
    print(f'Error: {e}')