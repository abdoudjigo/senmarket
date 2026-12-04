// Requêtes MongoDB de SenMarket (module 1, chapitre 3).
// Lancement : voir module_1/GUIDE.md, section « Voir que ça marche ».
const base = db.getSiblingDB("senmarket_principal");

print("=== 1) Téléphones avec au moins 6 Go de RAM");
printjson(base.produits.find(
  { categorie: "Téléphonie", "attributs.specs.ram_go": { $gte: 6 } },
  { _id: 0, produit_id: 1, nom: 1, "attributs.specs": 1 }
).toArray());

print("=== 2) Produits SANS attribut specs (normal : seuls les téléphones en ont)");
print("sans specs : " + base.produits.countDocuments({ "attributs.specs": { $exists: false } })
      + " sur " + base.produits.countDocuments());

print("=== 3) Note moyenne par produit, au moins 5 avis, meilleurs d'abord");
printjson(base.avis.aggregate([
  { $group: { _id: "$produit_id", note_moyenne: { $avg: "$note" }, nb_avis: { $sum: 1 } } },
  { $match: { nb_avis: { $gte: 5 } } },
  { $sort: { note_moyenne: -1, nb_avis: -1 } },
  { $limit: 5 }
]).toArray());

print("=== 4) Répartition des notes du produit le plus commenté");
const top = base.avis.aggregate([
  { $group: { _id: "$produit_id", nb: { $sum: 1 } } },
  { $sort: { nb: -1 } }, { $limit: 1 }
]).toArray()[0];
print("produit le plus commenté : " + top._id + " (" + top.nb + " avis)");
printjson(base.avis.aggregate([
  { $match: { produit_id: top._id } },
  { $group: { _id: "$note", nb: { $sum: 1 } } },
  { $sort: { _id: 1 } }
]).toArray());

print("=== 5a) Avis + fiche produit avec $lookup (une jointure DANS Mongo)");
printjson(base.avis.aggregate([
  { $limit: 2 },
  { $lookup: { from: "produits", localField: "produit_id", foreignField: "produit_id", as: "fiche" } },
  { $project: { _id: 0, avis_id: 1, note: 1, "fiche.nom": 1 } }
]).toArray());

print("=== 5b) Même information en DEUX requêtes depuis le code");
const deux = base.avis.find({}, { _id: 0, avis_id: 1, note: 1, produit_id: 1 }).limit(2).toArray();
deux.forEach(a => {
  a.nom = base.produits.findOne({ produit_id: a.produit_id }, { _id: 0, nom: 1 }).nom;
});
printjson(deux);
