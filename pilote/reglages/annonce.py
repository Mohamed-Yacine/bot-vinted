"""Ce que l'annonce Vinted dit de l'état et de la marque (règles E1 et E2 du 21/12/2026)."""
ETAT_ANNONCE = "Très bon état"      # choix de Yacine ; la description ne dit donc jamais « neuf, jamais porté »
MARQUE_ANNONCE = "Sans marque"      # ces cargos n'ont pas d'étiquette de marque cousue : c'est la réponse exacte
# Cherchées dans le formulaire Vinted et introuvables (PAVTROS : 22/12/2026) : « Sans marque », et le nom va dans le titre.
MARQUES_ABSENTES_DE_VINTED = {"pavtros"}
