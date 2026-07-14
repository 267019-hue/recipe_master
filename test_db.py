import sqlite3

conn = sqlite3.connect('data/recipes.db')
query = "SELECT title, title_norm FROM recipes WHERE title_norm LIKE '%pagace%' OR title_norm LIKE '%vinove%' OR title_norm LIKE '%rolada%' OR title_norm LIKE '%milka%'"
cursor = conn.execute(query)
for row in cursor.fetchall():
    print(row)
conn.close()
