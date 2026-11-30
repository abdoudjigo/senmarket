"""Orchestre le pipeline du module 0 : génération (facultative), nettoyage, puis tests.

Utilisation :
  python -m module_0.run_pipeline --run-date 2026-10-29 --generer --rows 10000 --defauts tous
  python -m module_0.run_pipeline --run-date 2026-10-29        (nettoyage seul sur des données existantes)

Code de retour : 0 si tout a réussi, 1 sinon. C'est ce code qu'Airflow lira au module 5.
"""
import argparse
import logging
import subprocess
import sys

from module_0 import chemins, generateur, nettoyage

log = logging.getLogger("pipeline")


def configurer_logs(run_date):
    """Journalise à l'écran et dans logs/pipeline_AAAA-MM-JJ.log."""
    dossier = chemins.ROOT / "logs"
    dossier.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(dossier / f"pipeline_{run_date}.log")],
    )


def lancer_tests():
    """Lance pytest sur module_0/tests s'il existe des fichiers de tests. Échoue si un test échoue."""
    dossier = chemins.ROOT / "module_0" / "tests"
    if not list(dossier.glob("test_*.py")):
        log.warning("Aucun test trouvé dans %s : étape ignorée", dossier)
        return
    resultat = subprocess.run([sys.executable, "-m", "pytest", "-q", str(dossier)], cwd=chemins.ROOT)
    if resultat.returncode != 0:
        raise SystemExit("Des tests ont échoué")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-date", required=True)
    ap.add_argument("--generer", action="store_true", help="génère les données brutes avant de nettoyer")
    ap.add_argument("--ecraser", action="store_true", help="autorise à écraser une partition brute existante")
    ap.add_argument("--rows", type=int, default=10_000)
    ap.add_argument("--jours", type=int, default=365)
    ap.add_argument("--defauts", nargs="*", default=[])
    ap.add_argument("--sans-tests", action="store_true")
    a = ap.parse_args(argv)

    # Si la partition n'existe pas et qu'on ne demande pas de la générer : message clair, aucun dossier créé
    if not chemins.raw(a.run_date).exists() and not a.generer:
        print(f"Aucune donnée brute pour {a.run_date}. Relance avec --generer pour les créer.", file=sys.stderr)
        return 1

    configurer_logs(a.run_date)
    try:
        if a.generer:
            log.info("Étape 1/3 : génération des données brutes (%d lignes)", a.rows)
            args = ["--run-date", a.run_date, "--rows", str(a.rows), "--jours", str(a.jours)]
            if a.defauts:
                args += ["--defauts", *a.defauts]
            if a.ecraser:
                args.append("--ecraser")
            generateur.main(args)
        else:
            log.info("Étape 1/3 : génération ignorée, on utilise les données brutes existantes")

        log.info("Étape 2/3 : nettoyage")
        nettoyage.main(["--run-date", a.run_date])

        if a.sans_tests:
            log.info("Étape 3/3 : tests ignorés (--sans-tests)")
        else:
            log.info("Étape 3/3 : tests")
            lancer_tests()
    except SystemExit as e:
        # Les modules signalent leurs erreurs par SystemExit("message clair")
        if e.code not in (0, None):
            log.error("Échec du pipeline : %s", e.code)
            return 1
    log.info("Pipeline terminé avec succès")
    return 0


if __name__ == "__main__":
    sys.exit(main())
