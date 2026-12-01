"""Générez des données SenMarket en deux étapes : une « vérité » propre, suivie de l'introduction de défauts contrôlés.

Utilisation : python -m module_0.generateur --run-date 2026-10-29 --rows 10000 --defauts tous
"""
import argparse
import shutil

import numpy as np
import pandas as pd

from module_0 import chemins

PRENOMS = ["Aïssatou", "Ndèye Fatou", "Cheikh", "Moussa", "Awa", "Ibrahima", "Hawa",
           "Mame Diarra", "Abdoulaye", "Fatou", "Oumar", "Khadija", "Mamadou", "Mouha"]
NOMS = ["Diop", "Sène", "Mbaye", "Ndiaye", "Diallo", "Fall", "Sow", "Ba", "Gueye", "Sarr", "Niass", "Djigo"]

# ville : (région, poids). Dakar domine.
VILLES = {"Dakar": ("Dakar", 33), "Pikine": ("Dakar", 5), "Rufisque": ("Dakar", 3),
          "Thiès": ("Thiès", 10), "Mbour": ("Thiès", 6), "Touba": ("Diourbel", 8),
          "Diourbel": ("Diourbel", 3), "Saint-Louis": ("Saint-Louis", 7),
          "Kaolack": ("Kaolack", 6), "Ziguinchor": ("Ziguinchor", 6),
          "Louga": ("Louga", 3), "Tambacounda": ("Tambacounda", 3),
          "Kolda": ("Kolda", 2), "Fatick": ("Fatick", 2)}

# Catalogue de référence : un produit appartient toujours à sa catégorie réelle.
CATALOGUE = {
    "Téléphonie": (["Smartphone Samsung A15", "Smartphone Tecno Spark", "Écouteurs sans fil",
                    "Chargeur rapide", "Coque de protection"], 5_000, 250_000),
    "Tissus et mode": (["Wax 6 yards", "Boubou brodé", "Tissu bazin", "Sandales en cuir",
                        "Sac à main"], 3_000, 80_000),
    "Alimentation": (["Riz brisé 50kg", "Huile végétale 5L", "Sucre 25kg", "Lait en poudre",
                      "Thé en sachets"], 1_000, 30_000),
    "Maison": (["Matelas mousse", "Set de casseroles", "Seau en plastique", "Natte tressée",
                "Ventilateur"], 3_000, 60_000),
    "Électroménager": (["Réfrigérateur", "Fer à repasser", "Mixeur", "Téléviseur 43 pouces",
                        "Climatiseur"], 15_000, 500_000),
    "Beauté": (["Beurre de karité", "Parfum", "Savon noir", "Huile de coco",
                "Crème éclaircissante"], 1_000, 25_000),
    "Informatique": (["Ordinateur portable", "Clé USB 64Go", "Souris sans fil", "Imprimante",
                      "Routeur WiFi"], 5_000, 400_000),
    "Sport et loisirs": (["Ballon de football", "Maillot", "Tapis de yoga", "Chaussures de sport",
                          "Raquette de tennis"], 3_000, 70_000),
}

# Taux par défaut de chaque défaut (proportion de lignes affectées dans la table cible)
TAUX = {"doublon_ligne": 0.05, "valeurs_manquantes": 0.08, "date_future": 0.02,
        "montant_texte": 0.03, "outlier": 0.01, "quantite_negative": 0.01,
        "paiement_orphelin": 0.01}


def ids(prefix, n):
    return [f"{prefix}{i:07d}" for i in range(1, n + 1)]


def generer_verite(run_date, rows, jours, rng):
    """Étape 1 : un jeu de données parfaitement cohérent (aucun défaut)."""
    fin = np.datetime64(run_date)
    n_cmd = max(int(rows / 2.5), 1)
    n_cli = max(rows // 3, 20)
    n_ven = 20

    villes = list(VILLES)
    p_ville = np.array([VILLES[v][1] for v in villes], dtype=float)
    p_ville /= p_ville.sum()

    def tirer_villes(n):
        return rng.choice(villes, n, p=p_ville)

    # --- clients
    v_cli = tirer_villes(n_cli)
    tel = [f"+221 7{a} {b:03d} {c:02d} {d:02d}" for a, b, c, d in zip(
        rng.integers(0, 9, n_cli), rng.integers(0, 1000, n_cli),
        rng.integers(0, 100, n_cli), rng.integers(0, 100, n_cli))]
    clients = pd.DataFrame({
        "client_id": ids("CLI", n_cli),
        "nom_client": [f"{a} {b}" for a, b in zip(rng.choice(PRENOMS, n_cli), rng.choice(NOMS, n_cli))],
        "email": [f"client{i}@exemple.sn" for i in range(1, n_cli + 1)],
        "telephone": tel,
        "ville": v_cli,
        "region": [VILLES[v][0] for v in v_cli],
        # inscription effectuée avant l’ouverture de la période de commande ; par conséquent, date de commande ≥ date d’inscription
        "date_inscription": (fin - (jours + rng.integers(0, 365, n_cli))).astype(str),
    })

    # --- vendeurs
    v_ven = tirer_villes(n_ven)
    vendeurs = pd.DataFrame({
        "vendeur_id": ids("VEN", n_ven),
        "nom_vendeur": [f"Boutique {n}" for n in rng.choice(NOMS, n_ven)],
        "ville": v_ven,
        "region": [VILLES[v][0] for v in v_ven],
    })

    # --- produits (from the reference catalogue)
    lignes_p = []
    for cat, (noms, lo, hi) in CATALOGUE.items():
        for nom in noms:
            lignes_p.append((nom, cat, max(1_000, int(rng.integers(lo, hi) // 500 * 500))))
    n_prod = len(lignes_p)
    produits = pd.DataFrame(lignes_p, columns=["nom_produit", "categorie", "prix_catalogue_xof"])
    produits.insert(0, "produit_id", ids("PRD", n_prod))
    produits["vendeur_id"] = rng.choice(vendeurs["vendeur_id"].to_numpy(), n_prod)
    produits["actif"] = True
    produits = produits[["produit_id", "nom_produit", "categorie", "vendeur_id",
                         "prix_catalogue_xof", "actif"]]
    popularite = rng.permutation(1 / np.arange(1, n_prod + 1))  # Zipf-like
    popularite /= popularite.sum()

    # --- commandes (quelques gros clients, beaucoup de petits)
    w_cli = rng.lognormal(0, 1, n_cli)
    w_cli /= w_cli.sum()
    cli_idx = rng.choice(n_cli, n_cmd, p=w_cli)
    date_cmd = fin - rng.integers(1, jours + 1, n_cmd)
    commandes = pd.DataFrame({
        "commande_id": ids("CMD", n_cmd),
        "client_id": clients["client_id"].to_numpy()[cli_idx],
        "date_commande": date_cmd.astype(str),
        "statut": rng.choice(["livree", "expediee", "en_cours", "annulee"], n_cmd,
                             p=[0.60, 0.15, 0.15, 0.10]),
    })

    # --- lignes_commande (Chaque commande comporte au moins une ligne)
    n_lig = max(rows, n_cmd)
    cmd_idx = np.sort(np.concatenate([np.arange(n_cmd), rng.integers(0, n_cmd, n_lig - n_cmd)]))
    prod_idx = rng.choice(n_prod, n_lig, p=popularite)
    qte = rng.choice([1, 2, 3, 4, 5], n_lig, p=[0.55, 0.25, 0.10, 0.06, 0.04])
    prix = np.rint(produits["prix_catalogue_xof"].to_numpy()[prod_idx]
                   * rng.uniform(0.9, 1.1, n_lig)).astype(np.int64)  # promo up to +-10%
    lignes = pd.DataFrame({
        "ligne_commande_id": ids("LIG", n_lig),
        "commande_id": commandes["commande_id"].to_numpy()[cmd_idx],
        "produit_id": produits["produit_id"].to_numpy()[prod_idx],
        "quantite": qte, "prix_unitaire_xof": prix, "montant_xof": qte * prix,
    })

    # --- Paiements : un par commande ; environ 2 % des commandes n’en comportent aucun (une réalité commerciale, et non un défaut)
    somme = np.bincount(cmd_idx, weights=lignes["montant_xof"].to_numpy(), minlength=n_cmd)
    a_paye = rng.random(n_cmd) > 0.02
    m = int(a_paye.sum())
    montant = np.rint(somme[a_paye]).astype(np.int64)
    montant = np.where(rng.random(m) < 0.01, (montant * 0.95).astype(np.int64), montant)  # fees/discount
    paiements = pd.DataFrame({
        "paiement_id": ids("PAI", m),
        "commande_id": commandes["commande_id"].to_numpy()[a_paye],
        "methode_paiement": rng.choice(["wave", "orange_money", "carte", "especes"], m,
                                       p=[0.45, 0.35, 0.08, 0.12]),
        "statut_paiement": rng.choice(["reussi", "echoue", "en_attente"], m, p=[0.90, 0.06, 0.04]),
        "montant_xof": montant,
        "date_paiement": date_cmd[a_paye].astype(str),
    })

    # --- avis : ~10 % des commandes livrées, concernant un produit présent dans la commande
    livrees = np.flatnonzero(commandes["statut"].to_numpy() == "livree")
    choix = np.sort(rng.choice(livrees, int(len(livrees) * 0.10), replace=False))
    premiere = np.searchsorted(cmd_idx, choix)  # première ligne de chaque commande sélectionnée
    d_avis = np.minimum(date_cmd[choix] + rng.integers(1, 15, len(choix)), fin - 1)
    avis = pd.DataFrame({
        "avis_id": ids("AVI", len(choix)),
        "client_id": commandes["client_id"].to_numpy()[choix],
        "produit_id": lignes["produit_id"].to_numpy()[premiere],
        "commande_id": commandes["commande_id"].to_numpy()[choix],
        "note": rng.choice([1, 2, 3, 4, 5], len(choix), p=[0.05, 0.07, 0.13, 0.35, 0.40]),
        "date_avis": d_avis.astype(str),
    })

    # --- navigation : vue des sessions -> panier -> début du paiement (tunnel ~35 % / ~15 %)
    n_s = int(2 * rows / 1.5)
    sess = np.array(ids("SES", n_s))
    s_prod = produits["produit_id"].to_numpy()[rng.choice(n_prod, n_s, p=popularite)]
    s_cli = pd.Series(rng.choice(clients["client_id"].to_numpy(), n_s))
    s_cli = s_cli.where(rng.random(n_s) >= 0.30, None)  # ~30 % de sessions anonymes
    debut = (fin - rng.integers(1, jours + 1, n_s)).astype("datetime64[s]") + rng.integers(0, 86_400, n_s)
    panier = rng.random(n_s) < 0.35
    paiement = panier & (rng.random(n_s) < 0.15 / 0.35)

    def evenements(masque, type_ev, decalage):
        return pd.DataFrame({
            "session_id": sess[masque], "client_id": s_cli[masque].to_numpy(),
            "produit_id": s_prod[masque], "type_evenement": type_ev,
            "date_evenement": (debut[masque] + decalage).astype(str)})

    nav = pd.concat([evenements(np.ones(n_s, bool), "vue_produit", 0),
                     evenements(panier, "ajout_panier", 60),
                     evenements(paiement, "debut_paiement", 120)])
    nav["date_evenement"] = nav["date_evenement"].str.replace("T", " ")
    nav = nav.sort_values(["session_id", "date_evenement"], kind="stable").reset_index(drop=True)
    nav.insert(0, "evenement_id", ids("NAV", len(nav)))

    return {"clients": clients, "vendeurs": vendeurs, "produits": produits, "commandes": commandes,
            "lignes_commande": lignes, "paiements": paiements, "avis": avis, "navigation": nav}


def abimer(tables, run_date, rng, defauts, taux):
    """Étape 2 : introduire des défauts et les dénombrer (ce décompte constitue notre vérité terrain)."""
    t = {k: v.copy() for k, v in tables.items()}
    bilan = []

    def noter(defaut, table, colonne, n):
        bilan.append((defaut, table, colonne, int(n)))

    def tirer(n, defaut):
        return rng.choice(n, size=int(n * taux[defaut]), replace=False)

    cl, lg = t["clients"], t["lignes_commande"]
    lg["montant_xof"] = lg["montant_xof"].astype("Int64")  # allows missing values

    if "valeurs_manquantes" in defauts:
        for col in ["nom_client", "email"]:
            i = tirer(len(cl), "valeurs_manquantes")
            cl.loc[i, col] = None
            noter("valeurs_manquantes", "clients", col, len(i))
        i = tirer(len(cl), "valeurs_manquantes")
        cl.loc[i, ["ville", "region"]] = None
        noter("valeurs_manquantes", "clients", "ville+region", len(i))
        i = tirer(len(lg), "valeurs_manquantes")
        lg.loc[i, "montant_xof"] = pd.NA
        noter("valeurs_manquantes", "lignes_commande", "montant_xof", len(i))

    if "date_future" in defauts:
        i = tirer(len(t["commandes"]), "date_future")
        t["commandes"].loc[i, "date_commande"] = (
            np.datetime64(run_date) + rng.integers(1, 31, len(i))).astype(str)
        noter("date_future", "commandes", "date_commande", len(i))

    if "outlier" in defauts:
        i = tirer(len(lg), "outlier")
        lg.loc[i, "prix_unitaire_xof"] = 99_999_999
        lg.loc[i, "montant_xof"] = lg.loc[i, "quantite"] * 99_999_999
        noter("outlier", "lignes_commande", "prix_unitaire_xof", len(i))

    if "quantite_negative" in defauts:
        i = tirer(len(lg), "quantite_negative")
        lg.loc[i, "quantite"] = -lg.loc[i, "quantite"]
        noter("quantite_negative", "lignes_commande", "quantite", len(i))

    if "montant_texte" in defauts:
        lg["montant_xof"] = lg["montant_xof"].astype(object)
        n_ok = 0
        for k in tirer(len(lg), "montant_texte"):
            m = lg.at[k, "montant_xof"]
            if pd.isna(m):
                continue
            m = int(m)
            formats = [f"{m:,}".replace(",", " ") + " FCFA", f"{m} F CFA",
                       f"{m:,}".replace(",", ".") + " XOF"]
            lg.at[k, "montant_xof"] = formats[int(rng.integers(0, 3))]
            n_ok += 1
        noter("montant_texte", "lignes_commande", "montant_xof", n_ok)

    if "paiement_orphelin" in defauts:
        i = tirer(len(t["paiements"]), "paiement_orphelin")
        t["paiements"].loc[i, "commande_id"] = [f"CMD-INCONNU-{k}" for k in range(len(i))]
        noter("paiement_orphelin", "paiements", "commande_id", len(i))

    if "doublon_ligne" in defauts:  # last, so copies are exact
        i = tirer(len(lg), "doublon_ligne")
        t["lignes_commande"] = pd.concat([lg, lg.iloc[i]], ignore_index=True)
        noter("doublon_ligne", "lignes_commande", "ligne entière", len(i))

    return t, bilan


def ecrire(tables, bilan, run_date, ecraser):
    """Écrivez dans un dossier temporaire, puis renommez : aucune partition partiellement écrite n’est jamais visible."""
    final = chemins.raw(run_date)
    if final.exists():
        if not ecraser:
            raise SystemExit(f"{final} existe déjà : relance avec --ecraser")
        shutil.rmtree(final)
    tmp = final.with_name(final.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for nom, df in tables.items():
        df.to_csv(tmp / f"{nom}.csv", index=False)
    pd.DataFrame(bilan, columns=["defaut", "table", "colonne", "nb_lignes"]).to_csv(
        tmp / "bilan_generation.csv", index=False)
    tmp.rename(final)
    return final


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-date", required=True)
    ap.add_argument("--rows", type=int, default=10_000, help="number of order lines")
    ap.add_argument("--jours", type=int, default=365)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--defauts", nargs="*", default=[], help="names, or 'tous'")
    ap.add_argument("--ecraser", action="store_true")
    a = ap.parse_args(argv)

    defauts = list(TAUX) if a.defauts == ["tous"] else a.defauts
    inconnus = set(defauts) - set(TAUX)
    if inconnus:
        raise SystemExit(f"Défauts inconnus : {sorted(inconnus)}. Valides : {list(TAUX)}")

    # Graine issue d'une valeur stable (graine + date) : mêmes entrées -> mêmes fichiers
    rng = np.random.default_rng([a.seed, int(a.run_date.replace("-", ""))])
    verite = generer_verite(a.run_date, a.rows, a.jours, rng)
    tables, bilan = abimer(verite, a.run_date, rng, defauts, TAUX)
    dossier = ecrire(tables, bilan, a.run_date, a.ecraser)
    print(f"OK -> {dossier} ({', '.join(f'{k}={len(v)}' for k, v in tables.items())})")


if __name__ == "__main__":
    main()
