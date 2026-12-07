import sqlite3
from inat_scraper.config import DB_PATH

genuine_dois = [
    '10.3897/zookeys.1173.104413',
    '10.3897/phytokeys.252.141635',
    '10.3897/zookeys.1042.66381'
]

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()
c.execute("DELETE FROM citations WHERE paper_id NOT IN (?, ?, ?)", genuine_dois)
c.execute("DELETE FROM papers WHERE id NOT IN (?, ?, ?)", genuine_dois)
c.execute("DELETE FROM observations WHERE id NOT IN (29374627, 118478029, 143704890, 70243152)")
c.execute("DELETE FROM contributors WHERE username NOT IN ('ashwinv', 'biomostrando', 'marojejy', 'vishwanathgowda')")
conn.commit()

print("Remaining genuine papers in database:", c.execute("SELECT COUNT(*) FROM papers").fetchone()[0])
print("Remaining genuine contributors in database:", c.execute("SELECT COUNT(*) FROM contributors").fetchone()[0])
print("Remaining genuine observations in database:", c.execute("SELECT COUNT(*) FROM observations").fetchone()[0])
print("Remaining genuine citations in database:", c.execute("SELECT COUNT(*) FROM citations").fetchone()[0])
conn.close()
