"""Contrôle croisé : la note moyenne par produit est-elle la même dans MongoDB et PostgreSQL ?

Les deux bases sont chargées depuis les mêmes Parquet. Si une moyenne
diffère, l'une des deux requêtes (ou l'un des deux chargements) est fausse.
Usage : PYTHONPATH=src python scripts/controle_croise_avis.py
"""
from senmarket_bases.connexions import client_mongo, connexion_postgres

ARRONDI = 6  # on compare à 6 décimales : évite les faux écarts d'arrondi flottant

client = client_mongo()
mongo = {
    doc["_id"]: round(doc["moyenne"], ARRONDI)
    for doc in client["senmarket_principal"]["avis"].aggregate(
        [{"$group": {"_id": "$produit_id", "moyenne": {"$avg": "$note"}}}])
}
client.close()

with connexion_postgres() as conn:
    sql = {
        produit: round(float(moyenne), ARRONDI)
        for produit, moyenne in conn.execute(
            "SELECT produit_id, avg(note) FROM principal.avis GROUP BY produit_id")
    }

ecarts = [p for p in sorted(set(mongo) | set(sql)) if mongo.get(p) != sql.get(p)]
print(f"produits avec avis : MongoDB={len(mongo)}  PostgreSQL={len(sql)}")
print(f"écarts : {len(ecarts)}")
for produit in ecarts[:5]:
    print(f"  {produit}: MongoDB={mongo.get(produit)}  PostgreSQL={sql.get(produit)}")
raise SystemExit(1 if ecarts else 0)
