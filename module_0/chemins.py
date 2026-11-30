"""Un emplacement unique qui sait où se trouvent les données. 
Tous les autres fichiers effectuent leurs importations à partir de là."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # senmarket/
DATA = ROOT / "data"

TABLES = ["clients", "vendeurs", "produits", "commandes",
          "lignes_commande", "paiements", "avis", "navigation"]


def raw(run_date: str) -> Path:
    return DATA / "raw" / f"date={run_date}"


def processed(run_date: str) -> Path:
    return DATA / "processed" / f"date={run_date}"


def rejected(run_date: str) -> Path:
    return DATA / "rejected" / f"date={run_date}"
