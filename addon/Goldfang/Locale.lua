-- Goldfang in the player's own language (2026-12-13, the owner: players on German, French, Spanish, Russian and
-- Portuguese clients got the guide in English, its quest, NPC and item names too).
--
-- Two halves:
--   the words   Goldfang's own fixed wording (the guide's steps, the Next box, the welcome window and the tour), by
--               their English text: ns.T("Hand in") and ns.TF("Kill {1}", name), where {1}, {2} are the values in the
--               order given (a translation may put them in another order). English is the key and the default, so a
--               word with no translation reads as it always did. Only the client's own language is built.
--   the names   quest titles, item, NPC and zone names as the game itself says them in the client's language, learned
--               as the game hands them out and kept per language in GoldfangDB.names (bounded). The quest data's
--               English name is shown until the game's is known. Nothing is ever looked up on an English client.
-- Matching stays by id: these names are for showing (and, on a client not in English, a second way to read an
-- objective's text, ns.ObjectiveTargets).
local _, ns = ...

local function secret(v) return issecretvalue and issecretvalue(v) end
local function english()
	if ns.EnglishClient then return ns.EnglishClient() end
	local l = GetLocale and GetLocale()
	return l == nil or l == "enUS" or l == "enGB"
end

-- ---------------------------------------------------------------- the words
-- MACHINE TRANSLATIONS awaiting a native speaker's check (2026-12-13): German, French, Spanish (Spain and Mexico),
-- Russian and Portuguese (Brazil). Each language is a function, run only on a client in that language.
local LANG = {}
local ALIAS = { esMX = "esES", ptPT = "ptBR" }

LANG.deDE = function() return {
	["Repair (gear at {1}%) and sell {2} ({3}) at {4}, {5} yd"] = "Repariere (Ausrüstung bei {1}%) und verkaufe {2} ({3}) bei {4}, {5} m",
	["Repair (gear at {1}%) at {2}, {3} yd"] = "Repariere (Ausrüstung bei {1}%) bei {2}, {3} m",
	["Sell {1} ({2}) at {3}, {4} yd"] = "Verkaufe {1} ({2}) bei {3}, {4} m",
	[": {1} free"] = ": {1} frei",
	["{1} gray"] = "{1} grauen Gegenstand",
	["{1} grays"] = "{1} graue Gegenstände",
	["{1} bag slot"] = "{1} Taschenplatz",
	["{1} bag slots"] = "{1} Taschenplätze",
	["{1} AH item"] = "{1} AH-Gegenstand",
	["{1} AH items"] = "{1} AH-Gegenstände",
	["Mail {1} to {2} (~{3}) at the mailbox, {4} yd"] = "Verschicke {1} an {2} (~{3}) am Briefkasten, {4} m",
	["{1} left"] = "Noch {1}",
	[": sell {1} at the next vendor"] = ": verkaufe {1} beim nächsten Händler",
	["Ammo low ({1}) · {2}, {3} yd"] = "Wenig Munition ({1}) · {2}, {3} m",
	["Food low ({1}) · {2}, {3} yd"] = "Wenig Essen ({1}) · {2}, {3} m",
	["Get the book {1} from {2}: {3} {4} ({5}/{6})"] = "Hole {1} bei {2}: {3} {4} ({5}/{6})",
	["Get the book {1}: {2} {3} ({4}/{5})"] = "Hole {1}: {2} {3} ({4}/{5})",
	["{1} {2} ({3}/{4}) comes from a quest"] = "{1} {2} ({3}/{4}) gibt es durch eine Quest",
	["Train {1} {2} ({3}/{4})"] = "Lerne {1} {2} ({3}/{4})",
	["{1}: train {2} here"] = "{1}: lerne hier {2}",
	["{1} {2}/{3}: {4} takes it to {5}."] = "{1} {2}/{3}: {4} bringt es auf {5}.",
	["the trainer"] = "der Lehrer",
	["Click: the arrow to the trainer."] = "Klick: der Pfeil zum Lehrer.",
	["Take {1} again"] = "{1} erneut annehmen",
	["Failed: abandon it and take it again"] = "Fehlgeschlagen: brich sie ab und nimm sie erneut an",
	-- the guide's steps
	["Accept {1}"] = "Annehmen: {1}",
	["Accept {1} (for later)"] = "Annehmen: {1} (für später)",
	["Hand in {1}"] = "Abgeben: {1}",
	["Do {1}"] = "Erledigen: {1}",
	["Kill {1}"] = "Töte {1}",
	["Find {1}"] = "Finde {1}",
	["Use {1}"] = "Benutze {1}",
	["Loot {1}"] = "Erbeute {1}",
	["Collect {1}"] = "Sammle {1}",
	["Get {1}"] = "Besorge {1}",
	["Buy {1}"] = "Kaufe {1}",
	["{1} at the auction house (~{2})"] = "{1} im Auktionshaus (~{2})",
	["Loot {1} first"] = "Erbeute zuerst {1}",
	["Take {1} from your bank"] = "Hole {1} aus deiner Bank",
	["Get {1} from your mail"] = "Hole {1} aus deiner Post",
	["{1} has {2}"] = "{1} hat {2}",
	["the bank"] = "die Bank",
	["the mailbox"] = "der Briefkasten",
	["Get {1} first"] = "Besorge zuerst {1}",
	["from {1}"] = "von {1}",
	["to {1}"] = "bei {1}",
	["for {1}"] = "für {1}",
	["do it in {1}"] = "zu erledigen in {1}",
	["a group quest: bring help or leave it"] = "eine Gruppenquest: nimm Hilfe mit oder lass sie aus",
	["level {1}, may be too hard"] = "Stufe {1}, vielleicht zu schwer",
	["(part {1})"] = "(Teil {1})",
	["(group of {1})"] = "(Gruppe mit {1})",
	["(group quest)"] = "(Gruppenquest)",
	["({1} min left!)"] = "(noch {1} Min.!)",
	["(timed: {1} min)"] = "(Zeitlimit: {1} Min.)",
	["(escort)"] = "(Eskorte)",
	["(for later)"] = "(für später)",
	["Use {1} on {2}, then hand in {3}"] = "Benutze {1} an {2}, dann gib {3} ab",
	["them"] = "das Ziel",
	["the item first (it's on your item button)"] = "zuerst den Gegenstand (er liegt auf deinem Gegenstandsknopf)",
	["a vendor"] = "ein Händler",
	["Use the {1}: {2} appears"] = "Benutze {1}: {2} erscheint",
	["object"] = "Objekt",
	["it"] = "es",
	["then kill {1}"] = "dann töte {1}",
	["Kill {1} for {2}"] = "Töte {1} für {2}",
	["Do {1} for {2}"] = "Erledige {1} für {2}",
	["(starts a quest)"] = "(startet eine Quest)",
	["(starts {1})"] = "(startet {1})",
	["Use {1} to start the quest"] = "Benutze {1}, um die Quest zu starten",
	["Use {1} to start {2}"] = "Benutze {1}, um {2} zu starten",
	["Click the item button"] = "Klicke auf den Gegenstandsknopf",
	["the quest item"] = "den Questgegenstand",
	["the item"] = "den Gegenstand",
	["quest {1}"] = "Quest {1}",
	["kill {1} on the way"] = "töte {1} auf dem Weg",
	["+{1} more"] = "+{1} weitere",
	["the quest giver"] = "Questgeber",
	["accept quest"] = "Quest annehmen",
	["accept {1} quests"] = "{1} Quests annehmen",
	["hand in quest"] = "Quest abgeben",
	["hand in {1} quests"] = "{1} Quests abgeben",
	["hand in and accept"] = "abgeben und annehmen",
	["use {1}, then {2}"] = "{1} benutzen, dann {2}",
	["{1} at {2}"] = "{2}: {1}",
	["{1} · hand in"] = "{1} · abgeben",
	["{1} · accept"] = "{1} · annehmen",
	["hand in {1} · accept {2}"] = "abgeben: {1} · annehmen: {2}",
	-- the Next box
	["Accept"] = "Annehmen", ["Loop"] = "Runde", ["Hand in"] = "Abgeben", ["Town"] = "Stadt", ["Grind"] = "Mobs farmen",
	["Fly"] = "Fliegen", ["Boat"] = "Schiff", ["Zeppelin"] = "Zeppelin", ["Hearth"] = "Ruhestein", ["Travel"] = "Reise",
	["Next: {1}"] = "Danach: {1}",
	["here"] = "hier",
	["Hand in: {1}"] = "Abgeben: {1}",
	["{1} for {2}"] = "{1} für {2}",
	["(inside {1})"] = "(in {1})",
	["(walks a loop)"] = "(läuft eine Runde)",
	["(walks a path)"] = "(läuft einen Weg ab)",
	["(no exact spot: search near here)"] = "(kein genauer Ort: hier in der Nähe suchen)",
	["downstairs"] = "unten",
	["Downstairs: in a cellar or a lower floor"] = "Unten: in einem Keller oder einem tieferen Stockwerk",
	["downstairs: take the stairs down"] = "unten: nimm die Treppe nach unten",
	["upstairs"] = "oben",
	["Upstairs: on a higher floor"] = "Oben: in einem höheren Stockwerk",
	["upstairs: take the stairs up"] = "oben: nimm die Treppe nach oben",
	["inside"] = "drinnen",
	["Inside the dungeon: the arrow goes to its entrance"] = "In der Instanz: der Pfeil zeigt zu ihrem Eingang",
	["inside the dungeon: go in"] = "in der Instanz: geh hinein",
	-- the welcome window
	["Welcome to Goldfang"] = "Willkommen bei Goldfang",
	["Your next step is always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Dein nächster Schritt steht immer im Guide-Fenster. Alles andere findest du unter Details. Ein Problem entdeckt? Klicke oben in Details auf Report.",
	["Your next gold steps are always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Deine nächsten Gold-Schritte stehen immer im Guide-Fenster. Alles andere findest du unter Details. Ein Problem entdeckt? Klicke oben in Details auf Report.",
	["Your route"] = "Deine Route",
	["Fastest: the best quests for your time, to 60"] = "Am schnellsten: die besten Quests für deine Zeit, bis Stufe 60",
	["Every quest: zone by zone, on after 60"] = "Jede Quest: Gebiet für Gebiet, auch nach Stufe 60",
	["Mount money"] = "Geld fürs Reittier",
	["Add farm and AH stops when I'm short for my mount"] = "Farm- und Auktionshaus-Stopps einplanen, wenn mir Geld fürs Reittier fehlt",
	["The route alone"] = "Nur die Route",
	["Show my mount money and what I'm short"] = "Zeig mir mein Reittiergeld und was mir fehlt",
	["No thanks"] = "Nein danke",
	["Dungeon quests"] = "Dungeonquests",
	["Help make Goldfang better?"] = "Hilfst du mit, Goldfang besser zu machen?",
	["Goldfang plans the route from how long quests really take and how fast mobs die, and its gold advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers combined from 3 or more players are published, never one player's, and never your name."] =
		"Goldfang plant die Route danach, wie lange Quests wirklich dauern und wie schnell Gegner fallen, und seine Goldtipps danach, was sich wirklich verkauft und was Gegner fallen lassen. Je mehr Spieler teilen, desto besser wird beides. Veröffentlicht werden nur Zahlen, die aus 3 oder mehr Spielern zusammengefasst sind, nie die eines einzelnen Spielers und nie dein Name.",
	["Share everything (recommended)"] = "Alles teilen (empfohlen)",
	["quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice"] =
		"Questzeiten und Kampftempo, dazu was sich wofür verkauft hat, Beute und Sammeln: für die Route und die Goldtipps",
	["Share leveling data only"] = "Nur Leveldaten teilen",
	["quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading"] =
		"Questzeiten, Kampftempo, deine Laufwege: was die Route schneller macht, nichts über deinen Handel",
	["Don't share"] = "Nichts teilen",
	["nothing leaves your PC"] = "nichts verlässt deinen PC",
	["Skip"] = "Überspringen",
	["Get the companion"] = "Begleit-App holen",
	["Start"] = "Los geht's",
	["Pick one for sharing to start (you can change it any time)"] = "Wähle eine Option zum Teilen, um zu starten (du kannst sie jederzeit ändern)",
	["All of it in Details > Settings later."] = "Alles davon kannst du später unter Details > Settings ändern.",
	["Sharing starts when you install the Goldfang companion (goldfang.gg)."] = "Das Teilen beginnt, sobald du die Goldfang-Begleit-App installierst (goldfang.gg).",
	["you're set. Details > Settings changes any of this."] = "alles bereit. Unter Details > Settings kannst du alles davon ändern.",
	["you're set, and thank you for sharing: the companion picks it up on its next update."] =
		"alles bereit, und danke fürs Teilen: die Begleit-App übernimmt es bei ihrer nächsten Aktualisierung.",
	["you're set, and thank you for sharing: it starts once the Goldfang companion is installed (goldfang.gg)."] =
		"alles bereit, und danke fürs Teilen: es beginnt, sobald die Goldfang-Begleit-App installiert ist (goldfang.gg).",
	-- What's new (its lines stay English)
	["What's new in {1}"] = "Neu in {1}",
	["What's new"] = "Neuigkeiten",
	["Share everything"] = "Alles teilen",
	["Leveling only"] = "Nur Leveln",
	["Not now"] = "Jetzt nicht",
	["Close"] = "Schließen",
	["Details > Settings > Help shows this again"] = "Details > Settings > Help zeigt dies erneut an",
	["Thank you: the companion picks it up on its next update."] = "Danke: die Begleit-App übernimmt es bei ihrer nächsten Aktualisierung.",
	-- the tour
	["The guide box"] = "Das Guide-Fenster",
	["This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings."] = "Dieses Fenster zeigt dir beim Spielen deinen nächsten Schritt. Fahre mit der Maus über eine Zeile, um mehr darüber zu sehen. Der Knopf Details öffnet den Rest von Goldfang, das Zahnrad öffnet Settings.",
	["Details"] = "Details",
	["Details holds everything else: your plan, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. If something looks wrong, click Report at the top of Details."] =
		"Unter Details findest du alles andere: deinen Plan, die Seite Gold und die Seiten des Levelguides. Im Auktionshaus öffnet sich daneben Goldfangs Leiste, und ohne deinen Klick passiert nichts. Wenn etwas falsch aussieht, klicke oben in Details auf Report.",
	["Details holds everything else: your goal, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. The Goldfang companion, a small Windows app linked on Details > Today, brings in your auction house's prices after each play session. If something looks wrong, click Report at the top of Details."] =
		"Unter Details findest du alles andere: dein Ziel, die Seite Gold und die Seiten des Levelguides. Im Auktionshaus öffnet sich daneben Goldfangs Leiste, und ohne deinen Klick passiert nichts. Die Goldfang-Begleit-App, ein kleines Windows-Programm mit Link unter Details > Today, liefert nach jeder Spielsitzung die Preise deines Auktionshauses. Wenn etwas falsch aussieht, klicke oben in Details auf Report.",
	["Help"] = "Hilfe",
	["The Goldfang companion"] = "Die Goldfang-Begleit-App",
	["Next"] = "Weiter",
	["Done"] = "Fertig",
	["{1} of {2}"] = "{1} von {2}",
} end

LANG.frFR = function() return {
	["Repair (gear at {1}%) and sell {2} ({3}) at {4}, {5} yd"] = "Réparez (équipement à {1}%) et vendez {2} ({3}) chez {4}, {5} m",
	["Repair (gear at {1}%) at {2}, {3} yd"] = "Réparez (équipement à {1}%) chez {2}, {3} m",
	["Sell {1} ({2}) at {3}, {4} yd"] = "Vendez {1} ({2}) chez {3}, {4} m",
	[": {1} free"] = " : {1} de libre",
	["{1} gray"] = "{1} objet gris",
	["{1} grays"] = "{1} objets gris",
	["{1} bag slot"] = "{1} emplacement de sac",
	["{1} bag slots"] = "{1} emplacements de sac",
	["{1} AH item"] = "{1} objet pour l'HV",
	["{1} AH items"] = "{1} objets pour l'HV",
	["Mail {1} to {2} (~{3}) at the mailbox, {4} yd"] = "Envoyez {1} à {2} (~{3}) à la boîte aux lettres, {4} m",
	["{1} left"] = "Il reste {1}",
	[": sell {1} at the next vendor"] = " : vendez {1} au prochain marchand",
	["Ammo low ({1}) · {2}, {3} yd"] = "Peu de munitions ({1}) · {2}, {3} m",
	["Food low ({1}) · {2}, {3} yd"] = "Peu de nourriture ({1}) · {2}, {3} m",
	["Get the book {1} from {2}: {3} {4} ({5}/{6})"] = "Obtenez {1} auprès de {2} : {3} {4} ({5}/{6})",
	["Get the book {1}: {2} {3} ({4}/{5})"] = "Obtenez {1} : {2} {3} ({4}/{5})",
	["{1} {2} ({3}/{4}) comes from a quest"] = "{1} {2} ({3}/{4}) s'obtient par une quête",
	["Train {1} {2} ({3}/{4})"] = "Apprenez {1} {2} ({3}/{4})",
	["{1}: train {2} here"] = "{1} : apprenez {2} ici",
	["{1} {2}/{3}: {4} takes it to {5}."] = "{1} {2}/{3} : {4} le porte à {5}.",
	["the trainer"] = "le maître",
	["Click: the arrow to the trainer."] = "Clic : la flèche vers le maître.",

	["Take {1} again"] = "Reprendre {1}",
	["Failed: abandon it and take it again"] = "Échouée : abandonnez-la et reprenez-la",
	["Accept {1}"] = "Accepter : {1}",
	["Accept {1} (for later)"] = "Accepter : {1} (pour plus tard)",
	["Hand in {1}"] = "Rendre : {1}",
	["Do {1}"] = "Faire : {1}",
	["Kill {1}"] = "Tuer {1}",
	["Find {1}"] = "Trouver {1}",
	["Use {1}"] = "Utiliser {1}",
	["Loot {1}"] = "Ramasser {1}",
	["Collect {1}"] = "Collecter {1}",
	["Get {1}"] = "Obtenir {1}",
	["Buy {1}"] = "Acheter {1}",
	["{1} at the auction house (~{2})"] = "{1} à l'hôtel des ventes (~{2})",
	["Loot {1} first"] = "Ramasser d'abord {1}",
	["Take {1} from your bank"] = "Prendre {1} à la banque",
	["Get {1} from your mail"] = "Prendre {1} dans votre courrier",
	["{1} has {2}"] = "{1} en a {2}",
	["the bank"] = "la banque",
	["the mailbox"] = "la boîte aux lettres",
	["Get {1} first"] = "Obtenir d'abord {1}",
	["from {1}"] = "auprès de {1}",
	["to {1}"] = "à {1}",
	["for {1}"] = "pour {1}",
	["do it in {1}"] = "à faire dans {1}",
	["a group quest: bring help or leave it"] = "une quête de groupe : venez accompagné ou laissez-la",
	["level {1}, may be too hard"] = "niveau {1}, peut-être trop difficile",
	["(part {1})"] = "(partie {1})",
	["(group of {1})"] = "(groupe de {1})",
	["(group quest)"] = "(quête de groupe)",
	["({1} min left!)"] = "(plus que {1} min !)",
	["(timed: {1} min)"] = "(chronométrée : {1} min)",
	["(escort)"] = "(escorte)",
	["(for later)"] = "(pour plus tard)",
	["Use {1} on {2}, then hand in {3}"] = "Utiliser {1} sur {2}, puis rendre {3}",
	["them"] = "la cible",
	["the item first (it's on your item button)"] = "l'objet d'abord (il est sur votre bouton d'objet)",
	["a vendor"] = "un marchand",
	["Use the {1}: {2} appears"] = "Utiliser {1} : {2} apparaît",
	["object"] = "objet",
	["it"] = "la cible",
	["then kill {1}"] = "puis tuer {1}",
	["Kill {1} for {2}"] = "Tuer {1} pour {2}",
	["Do {1} for {2}"] = "Faire {1} pour {2}",
	["(starts a quest)"] = "(lance une quête)",
	["(starts {1})"] = "(lance {1})",
	["Use {1} to start the quest"] = "Utiliser {1} pour lancer la quête",
	["Use {1} to start {2}"] = "Utiliser {1} pour lancer {2}",
	["Click the item button"] = "Cliquez sur le bouton d'objet",
	["the quest item"] = "l'objet de quête",
	["the item"] = "l'objet",
	["quest {1}"] = "quête {1}",
	["kill {1} on the way"] = "tuer {1} en chemin",
	["+{1} more"] = "+{1} autres",
	["the quest giver"] = "Donneur de quête",
	["accept quest"] = "accepter la quête",
	["accept {1} quests"] = "accepter {1} quêtes",
	["hand in quest"] = "rendre la quête",
	["hand in {1} quests"] = "rendre {1} quêtes",
	["hand in and accept"] = "rendre et accepter",
	["use {1}, then {2}"] = "utiliser {1}, puis {2}",
	["{1} at {2}"] = "{2} : {1}",
	["{1} · hand in"] = "{1} · rendre",
	["{1} · accept"] = "{1} · accepter",
	["hand in {1} · accept {2}"] = "rendre {1} · accepter {2}",
	["Accept"] = "Accepter", ["Loop"] = "Boucle", ["Hand in"] = "Rendre", ["Town"] = "Ville", ["Grind"] = "Farmer",
	["Fly"] = "Vol", ["Boat"] = "Bateau", ["Zeppelin"] = "Zeppelin", ["Hearth"] = "Pierre de foyer", ["Travel"] = "Voyage",
	["Next: {1}"] = "Ensuite : {1}",
	["here"] = "ici",
	["Hand in: {1}"] = "Rendre : {1}",
	["{1} for {2}"] = "{1} pour {2}",
	["(inside {1})"] = "(dans {1})",
	["(walks a loop)"] = "(fait une ronde)",
	["(walks a path)"] = "(se déplace sur un chemin)",
	["(no exact spot: search near here)"] = "(pas d'endroit exact : cherchez près d'ici)",
	["downstairs"] = "en bas",
	["Downstairs: in a cellar or a lower floor"] = "En bas : dans une cave ou à un étage inférieur",
	["downstairs: take the stairs down"] = "en bas : descendez l'escalier",
	["upstairs"] = "en haut",
	["Upstairs: on a higher floor"] = "En haut : à un étage supérieur",
	["upstairs: take the stairs up"] = "en haut : montez l'escalier",
	["inside"] = "à l'intérieur",
	["Inside the dungeon: the arrow goes to its entrance"] = "Dans le donjon : la flèche indique son entrée",
	["inside the dungeon: go in"] = "dans le donjon : entrez",
	["Welcome to Goldfang"] = "Bienvenue dans Goldfang",
	["Your next step is always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Votre prochaine étape est toujours dans la fenêtre du guide. Tout le reste se trouve dans Details. Un problème ? Cliquez sur Report en haut de Details.",
	["Your next gold steps are always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Vos prochaines étapes pour l'or sont toujours dans la fenêtre du guide. Tout le reste se trouve dans Details. Un problème ? Cliquez sur Report en haut de Details.",
	["Your route"] = "Votre itinéraire",
	["Fastest: the best quests for your time, to 60"] = "Le plus rapide : les meilleures quêtes pour votre temps, jusqu'au niveau 60",
	["Every quest: zone by zone, on after 60"] = "Toutes les quêtes : zone par zone, et après le niveau 60",
	["Mount money"] = "Argent pour la monture",
	["Add farm and AH stops when I'm short for my mount"] = "Ajouter des arrêts farm et hôtel des ventes quand il me manque de l'or pour ma monture",
	["The route alone"] = "L'itinéraire seul",
	["Show my mount money and what I'm short"] = "Afficher l'argent pour ma monture et ce qu'il me manque",
	["No thanks"] = "Non merci",
	["Dungeon quests"] = "Quêtes de donjon",
	["Help make Goldfang better?"] = "Aider à améliorer Goldfang ?",
	["Goldfang plans the route from how long quests really take and how fast mobs die, and its gold advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers combined from 3 or more players are published, never one player's, and never your name."] =
		"Goldfang prévoit l'itinéraire selon le temps que prennent vraiment les quêtes et la vitesse à laquelle les monstres meurent, et ses conseils pour l'or selon ce qui se vend vraiment et ce que lâchent les monstres. Plus les joueurs partagent, meilleurs ils deviennent. Seuls des chiffres regroupant 3 joueurs ou plus sont publiés, jamais ceux d'un seul joueur, et jamais votre nom.",
	["Share everything (recommended)"] = "Tout partager (recommandé)",
	["quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice"] =
		"durées des quêtes et rythme des combats, plus ce qui s'est vendu et à quel prix, le butin et la récolte : pour l'itinéraire et les conseils pour l'or",
	["Share leveling data only"] = "Partager seulement les données de progression",
	["quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading"] =
		"durées des quêtes, rythme des combats, vos trajets : ce qui accélère l'itinéraire, rien sur votre commerce",
	["Don't share"] = "Ne pas partager",
	["nothing leaves your PC"] = "rien ne quitte votre PC",
	["Skip"] = "Passer",
	["Get the companion"] = "Obtenir le compagnon",
	["Start"] = "Commencer",
	["Pick one for sharing to start (you can change it any time)"] = "Choisissez une option de partage pour commencer (vous pourrez la changer à tout moment)",
	["All of it in Details > Settings later."] = "Tout cela se règle plus tard dans Details > Settings.",
	["Sharing starts when you install the Goldfang companion (goldfang.gg)."] = "Le partage commence dès que vous installez l'application compagnon Goldfang (goldfang.gg).",
	["you're set. Details > Settings changes any of this."] = "c'est prêt. Details > Settings permet de modifier tout cela.",
	["you're set, and thank you for sharing: the companion picks it up on its next update."] =
		"c'est prêt, et merci de partager : l'application compagnon le prendra en compte à sa prochaine mise à jour.",
	["you're set, and thank you for sharing: it starts once the Goldfang companion is installed (goldfang.gg)."] =
		"c'est prêt, et merci de partager : cela commencera une fois l'application compagnon Goldfang installée (goldfang.gg).",
	["What's new in {1}"] = "Nouveautés de la version {1}",
	["What's new"] = "Nouveautés",
	["Share everything"] = "Tout partager",
	["Leveling only"] = "Progression seulement",
	["Not now"] = "Pas maintenant",
	["Close"] = "Fermer",
	["Details > Settings > Help shows this again"] = "Details > Settings > Help affiche cette fenêtre à nouveau",
	["Thank you: the companion picks it up on its next update."] = "Merci : l'application compagnon le prendra en compte à sa prochaine mise à jour.",
	["The guide box"] = "La fenêtre du guide",
	["This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings."] = "Cette fenêtre affiche votre prochaine étape pendant que vous jouez. Survolez une ligne pour en savoir plus. Le bouton Details ouvre le reste de Goldfang, et le bouton en forme d'engrenage ouvre Settings.",
	["Details"] = "Details",
	["Details holds everything else: your plan, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. If something looks wrong, click Report at the top of Details."] =
		"Details contient tout le reste : votre plan, la page Gold et les pages du guide de progression. À l'hôtel des ventes, la fenêtre de Goldfang s'ouvre à côté, et rien ne se passe sans votre clic. Si quelque chose semble faux, cliquez sur Report en haut de Details.",
	["Details holds everything else: your goal, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. The Goldfang companion, a small Windows app linked on Details > Today, brings in your auction house's prices after each play session. If something looks wrong, click Report at the top of Details."] =
		"Details contient tout le reste : votre objectif, la page Gold et les pages du guide de progression. À l'hôtel des ventes, la fenêtre de Goldfang s'ouvre à côté, et rien ne se passe sans votre clic. L'application compagnon Goldfang, un petit programme Windows dont le lien est dans Details > Today, ajoute après chaque session de jeu les prix de votre hôtel des ventes. Si quelque chose semble faux, cliquez sur Report en haut de Details.",
	["Help"] = "Aide",
	["The Goldfang companion"] = "L'application compagnon Goldfang",
	["Next"] = "Suivant",
	["Done"] = "Terminé",
	["{1} of {2}"] = "{1} sur {2}",
} end

LANG.esES = function() return {
	["Repair (gear at {1}%) and sell {2} ({3}) at {4}, {5} yd"] = "Repara (equipo al {1}%) y vende {2} ({3}) a {4}, {5} m",
	["Repair (gear at {1}%) at {2}, {3} yd"] = "Repara (equipo al {1}%) con {2}, {3} m",
	["Sell {1} ({2}) at {3}, {4} yd"] = "Vende {1} ({2}) a {3}, {4} m",
	[": {1} free"] = ": {1} libre",
	["{1} gray"] = "{1} objeto gris",
	["{1} grays"] = "{1} objetos grises",
	["{1} bag slot"] = "{1} hueco de bolsa",
	["{1} bag slots"] = "{1} huecos de bolsa",
	["{1} AH item"] = "{1} objeto para la subasta",
	["{1} AH items"] = "{1} objetos para la subasta",
	["Mail {1} to {2} (~{3}) at the mailbox, {4} yd"] = "Envía {1} a {2} (~{3}) en el buzón, {4} m",
	["{1} left"] = "Queda {1}",
	[": sell {1} at the next vendor"] = ": vende {1} al próximo vendedor",
	["Ammo low ({1}) · {2}, {3} yd"] = "Poca munición ({1}) · {2}, {3} m",
	["Food low ({1}) · {2}, {3} yd"] = "Poca comida ({1}) · {2}, {3} m",
	["Get the book {1} from {2}: {3} {4} ({5}/{6})"] = "Consigue {1} de {2}: {3} {4} ({5}/{6})",
	["Get the book {1}: {2} {3} ({4}/{5})"] = "Consigue {1}: {2} {3} ({4}/{5})",
	["{1} {2} ({3}/{4}) comes from a quest"] = "{1} {2} ({3}/{4}) se obtiene con una misión",
	["Train {1} {2} ({3}/{4})"] = "Aprende {1} {2} ({3}/{4})",
	["{1}: train {2} here"] = "{1}: aprende {2} aquí",
	["{1} {2}/{3}: {4} takes it to {5}."] = "{1} {2}/{3}: {4} lo sube a {5}.",
	["the trainer"] = "el instructor",
	["Click: the arrow to the trainer."] = "Clic: la flecha hacia el instructor.",

	["Take {1} again"] = "Volver a aceptar {1}",
	["Failed: abandon it and take it again"] = "Fallida: abandónala y acéptala otra vez",
	["Accept {1}"] = "Aceptar: {1}",
	["Accept {1} (for later)"] = "Aceptar: {1} (para más tarde)",
	["Hand in {1}"] = "Entregar: {1}",
	["Do {1}"] = "Hacer: {1}",
	["Kill {1}"] = "Matar {1}",
	["Find {1}"] = "Encontrar {1}",
	["Use {1}"] = "Usar {1}",
	["Loot {1}"] = "Saquear {1}",
	["Collect {1}"] = "Recoger {1}",
	["Get {1}"] = "Conseguir {1}",
	["Buy {1}"] = "Comprar {1}",
	["{1} at the auction house (~{2})"] = "{1} en la casa de subastas (~{2})",
	["Loot {1} first"] = "Saquear primero {1}",
	["Take {1} from your bank"] = "Sacar {1} de tu banco",
	["Get {1} from your mail"] = "Recoger {1} de tu correo",
	["{1} has {2}"] = "{1} tiene {2}",
	["the bank"] = "el banco",
	["the mailbox"] = "el buzón",
	["Get {1} first"] = "Conseguir primero {1}",
	["from {1}"] = "de {1}",
	["to {1}"] = "a {1}",
	["for {1}"] = "para {1}",
	["do it in {1}"] = "se hace en {1}",
	["a group quest: bring help or leave it"] = "una misión de grupo: lleva ayuda o déjala",
	["level {1}, may be too hard"] = "nivel {1}, puede ser demasiado difícil",
	["(part {1})"] = "(parte {1})",
	["(group of {1})"] = "(grupo de {1})",
	["(group quest)"] = "(misión de grupo)",
	["({1} min left!)"] = "(¡quedan {1} min!)",
	["(timed: {1} min)"] = "(con tiempo: {1} min)",
	["(escort)"] = "(escolta)",
	["(for later)"] = "(para más tarde)",
	["Use {1} on {2}, then hand in {3}"] = "Usar {1} en {2} y después entregar {3}",
	["them"] = "el objetivo",
	["the item first (it's on your item button)"] = "primero el objeto (está en tu botón de objeto)",
	["a vendor"] = "un vendedor",
	["Use the {1}: {2} appears"] = "Usar {1}: aparece {2}",
	["object"] = "objeto",
	["it"] = "el objetivo",
	["then kill {1}"] = "después matar {1}",
	["Kill {1} for {2}"] = "Matar {1} para {2}",
	["Do {1} for {2}"] = "Hacer {1} para {2}",
	["(starts a quest)"] = "(inicia una misión)",
	["(starts {1})"] = "(inicia {1})",
	["Use {1} to start the quest"] = "Usar {1} para iniciar la misión",
	["Use {1} to start {2}"] = "Usar {1} para iniciar {2}",
	["Click the item button"] = "Haz clic en el botón de objeto",
	["the quest item"] = "el objeto de misión",
	["the item"] = "el objeto",
	["quest {1}"] = "misión {1}",
	["kill {1} on the way"] = "matar {1} por el camino",
	["+{1} more"] = "+{1} más",
	["the quest giver"] = "Quien da la misión",
	["accept quest"] = "aceptar misión",
	["accept {1} quests"] = "aceptar {1} misiones",
	["hand in quest"] = "entregar misión",
	["hand in {1} quests"] = "entregar {1} misiones",
	["hand in and accept"] = "entregar y aceptar",
	["use {1}, then {2}"] = "usar {1} y después {2}",
	["{1} at {2}"] = "{2}: {1}",
	["{1} · hand in"] = "{1} · entregar",
	["{1} · accept"] = "{1} · aceptar",
	["hand in {1} · accept {2}"] = "entregar {1} · aceptar {2}",
	["Accept"] = "Aceptar", ["Loop"] = "Ronda", ["Hand in"] = "Entregar", ["Town"] = "Ciudad", ["Grind"] = "Farmear",
	["Fly"] = "Volar", ["Boat"] = "Barco", ["Zeppelin"] = "Zepelín", ["Hearth"] = "Piedra de hogar", ["Travel"] = "Viaje",
	["Next: {1}"] = "Después: {1}",
	["here"] = "aquí",
	["Hand in: {1}"] = "Entregar: {1}",
	["{1} for {2}"] = "{1} para {2}",
	["(inside {1})"] = "(dentro de {1})",
	["(walks a loop)"] = "(hace una ronda)",
	["(walks a path)"] = "(recorre un camino)",
	["(no exact spot: search near here)"] = "(sin lugar exacto: busca por aquí cerca)",
	["downstairs"] = "abajo",
	["Downstairs: in a cellar or a lower floor"] = "Abajo: en un sótano o un piso inferior",
	["downstairs: take the stairs down"] = "abajo: baja por las escaleras",
	["upstairs"] = "arriba",
	["Upstairs: on a higher floor"] = "Arriba: en un piso superior",
	["upstairs: take the stairs up"] = "arriba: sube por las escaleras",
	["inside"] = "dentro",
	["Inside the dungeon: the arrow goes to its entrance"] = "Dentro de la mazmorra: la flecha señala su entrada",
	["inside the dungeon: go in"] = "dentro de la mazmorra: entra",
	["Welcome to Goldfang"] = "Bienvenido a Goldfang",
	["Your next step is always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Tu siguiente paso siempre está en la ventana de la guía. Todo lo demás está en Details. ¿Ves un problema? Haz clic en Report arriba en Details.",
	["Your next gold steps are always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Tus siguientes pasos para ganar oro siempre están en la ventana de la guía. Todo lo demás está en Details. ¿Ves un problema? Haz clic en Report arriba en Details.",
	["Your route"] = "Tu ruta",
	["Fastest: the best quests for your time, to 60"] = "La más rápida: las mejores misiones para tu tiempo, hasta el nivel 60",
	["Every quest: zone by zone, on after 60"] = "Todas las misiones: zona por zona, también después del nivel 60",
	["Mount money"] = "Dinero para la montura",
	["Add farm and AH stops when I'm short for my mount"] = "Añadir paradas de farmeo y subasta cuando me falte dinero para la montura",
	["The route alone"] = "Solo la ruta",
	["Show my mount money and what I'm short"] = "Mostrar mi dinero para la montura y lo que me falta",
	["No thanks"] = "No, gracias",
	["Dungeon quests"] = "Misiones de mazmorra",
	["Help make Goldfang better?"] = "¿Ayudas a mejorar Goldfang?",
	["Goldfang plans the route from how long quests really take and how fast mobs die, and its gold advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers combined from 3 or more players are published, never one player's, and never your name."] =
		"Goldfang planifica la ruta según lo que tardan de verdad las misiones y lo rápido que mueren los enemigos, y sus consejos de oro según lo que de verdad se vende y lo que sueltan los enemigos. Cuantos más jugadores comparten, mejores son ambos. Solo se publican cifras combinadas de 3 o más jugadores, nunca las de un solo jugador y nunca tu nombre.",
	["Share everything (recommended)"] = "Compartir todo (recomendado)",
	["quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice"] =
		"tiempos de misión y ritmo de combate, además de lo que se vendió y por cuánto, botín y recolección: para la ruta y los consejos de oro",
	["Share leveling data only"] = "Compartir solo datos de subida de nivel",
	["quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading"] =
		"tiempos de misión, ritmo de combate, tus recorridos: lo que hace la ruta más rápida, nada sobre tu comercio",
	["Don't share"] = "No compartir",
	["nothing leaves your PC"] = "nada sale de tu PC",
	["Skip"] = "Omitir",
	["Get the companion"] = "Obtener la aplicación complementaria",
	["Start"] = "Empezar",
	["Pick one for sharing to start (you can change it any time)"] = "Elige una opción para compartir y empezar (puedes cambiarla cuando quieras)",
	["All of it in Details > Settings later."] = "Todo esto se puede cambiar luego en Details > Settings.",
	["Sharing starts when you install the Goldfang companion (goldfang.gg)."] = "Se empieza a compartir cuando instalas la aplicación complementaria de Goldfang (goldfang.gg).",
	["you're set. Details > Settings changes any of this."] = "todo listo. En Details > Settings puedes cambiar cualquier cosa de esto.",
	["you're set, and thank you for sharing: the companion picks it up on its next update."] =
		"todo listo, y gracias por compartir: la aplicación complementaria lo recogerá en su próxima actualización.",
	["you're set, and thank you for sharing: it starts once the Goldfang companion is installed (goldfang.gg)."] =
		"todo listo, y gracias por compartir: empezará cuando instales la aplicación complementaria de Goldfang (goldfang.gg).",
	["What's new in {1}"] = "Novedades de la versión {1}",
	["What's new"] = "Novedades",
	["Share everything"] = "Compartir todo",
	["Leveling only"] = "Solo subida de nivel",
	["Not now"] = "Ahora no",
	["Close"] = "Cerrar",
	["Details > Settings > Help shows this again"] = "Details > Settings > Help vuelve a mostrar esto",
	["Thank you: the companion picks it up on its next update."] = "Gracias: la aplicación complementaria lo recogerá en su próxima actualización.",
	["The guide box"] = "La ventana de la guía",
	["This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings."] = "Esta ventana muestra tu siguiente paso mientras juegas. Pasa el ratón por cualquier línea para ver más. El botón Details abre el resto de Goldfang y el botón del engranaje abre Settings.",
	["Details"] = "Details",
	["Details holds everything else: your plan, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. If something looks wrong, click Report at the top of Details."] =
		"En Details está todo lo demás: tu plan, la página Gold y las páginas de la guía de subida de nivel. En la casa de subastas, el panel de Goldfang se abre al lado, y no pasa nada si no haces clic. Si algo parece estar mal, haz clic en Report arriba en Details.",
	["Details holds everything else: your goal, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. The Goldfang companion, a small Windows app linked on Details > Today, brings in your auction house's prices after each play session. If something looks wrong, click Report at the top of Details."] =
		"En Details está todo lo demás: tu objetivo, la página Gold y las páginas de la guía de subida de nivel. En la casa de subastas, el panel de Goldfang se abre al lado, y no pasa nada si no haces clic. La aplicación complementaria de Goldfang, un pequeño programa de Windows enlazado en Details > Today, añade tras cada sesión de juego los precios de tu casa de subastas. Si algo parece estar mal, haz clic en Report arriba en Details.",
	["Help"] = "Ayuda",
	["The Goldfang companion"] = "La aplicación complementaria de Goldfang",
	["Next"] = "Siguiente",
	["Done"] = "Hecho",
	["{1} of {2}"] = "{1} de {2}",
} end

LANG.ruRU = function() return {
	["Repair (gear at {1}%) and sell {2} ({3}) at {4}, {5} yd"] = "Почините вещи (прочность {1}%) и продайте {2} ({3}): {4}, {5} м",
	["Repair (gear at {1}%) at {2}, {3} yd"] = "Почините вещи (прочность {1}%): {2}, {3} м",
	["Sell {1} ({2}) at {3}, {4} yd"] = "Продайте {1} ({2}): {3}, {4} м",
	[": {1} free"] = ": свободно {1}",
	["{1} gray"] = "серые предметы: {1}",
	["{1} grays"] = "серые предметы: {1}",
	["{1} bag slot"] = "ячейки сумок: {1}",
	["{1} bag slots"] = "ячейки сумок: {1}",
	["{1} AH item"] = "предметы для аукциона: {1}",
	["{1} AH items"] = "предметы для аукциона: {1}",
	["Mail {1} to {2} (~{3}) at the mailbox, {4} yd"] = "Отправьте {1} персонажу {2} (~{3}) из почтового ящика, {4} м",
	["{1} left"] = "Осталось: {1}",
	[": sell {1} at the next vendor"] = ": продайте {1} следующему торговцу",
	["Ammo low ({1}) · {2}, {3} yd"] = "Мало боеприпасов ({1}) · {2}, {3} м",
	["Food low ({1}) · {2}, {3} yd"] = "Мало еды ({1}) · {2}, {3} м",
	["Get the book {1} from {2}: {3} {4} ({5}/{6})"] = "Возьмите {1} ({2}): {3} {4} ({5}/{6})",
	["Get the book {1}: {2} {3} ({4}/{5})"] = "Возьмите {1}: {2} {3} ({4}/{5})",
	["{1} {2} ({3}/{4}) comes from a quest"] = "{1} {2} ({3}/{4}) дается за задание",
	["Train {1} {2} ({3}/{4})"] = "Изучите {1} {2} ({3}/{4})",
	["{1}: train {2} here"] = "{1}: изучите здесь {2}",
	["{1} {2}/{3}: {4} takes it to {5}."] = "{1} {2}/{3}: {4} повышает предел до {5}.",
	["the trainer"] = "учитель",
	["Click: the arrow to the trainer."] = "Щелчок: стрелка к учителю.",

	["Take {1} again"] = "Взять снова: {1}",
	["Failed: abandon it and take it again"] = "Провалено: откажитесь от задания и возьмите его снова",
	["Accept {1}"] = "Взять задание: {1}",
	["Accept {1} (for later)"] = "Взять задание: {1} (на потом)",
	["Hand in {1}"] = "Сдать задание: {1}",
	["Do {1}"] = "Выполнить: {1}",
	["Kill {1}"] = "Убить: {1}",
	["Find {1}"] = "Найти: {1}",
	["Use {1}"] = "Использовать: {1}",
	["Loot {1}"] = "Добыть: {1}",
	["Collect {1}"] = "Собрать: {1}",
	["Get {1}"] = "Получить: {1}",
	["Buy {1}"] = "Купить: {1}",
	["{1} at the auction house (~{2})"] = "{1} на аукционе (~{2})",
	["Loot {1} first"] = "Сначала добыть: {1}",
	["Take {1} from your bank"] = "Забрать из банка: {1}",
	["Get {1} from your mail"] = "Забрать из почты: {1}",
	["{1} has {2}"] = "{1}: есть {2}",
	["the bank"] = "банк",
	["the mailbox"] = "почтовый ящик",
	["Get {1} first"] = "Сначала получить: {1}",
	["from {1}"] = "выдаёт: {1}",
	["to {1}"] = "принимает: {1}",
	["for {1}"] = "задание: {1}",
	["do it in {1}"] = "где выполнять: {1}",
	["a group quest: bring help or leave it"] = "групповое задание: возьмите помощь или пропустите его",
	["level {1}, may be too hard"] = "уровень {1}, может быть слишком сложным",
	["(part {1})"] = "(часть {1})",
	["(group of {1})"] = "(группа из {1})",
	["(group quest)"] = "(групповое задание)",
	["({1} min left!)"] = "(осталось {1} мин!)",
	["(timed: {1} min)"] = "(на время: {1} мин)",
	["(escort)"] = "(сопровождение)",
	["(for later)"] = "(на потом)",
	["Use {1} on {2}, then hand in {3}"] = "Использовать {1} (цель: {2}), затем сдать: {3}",
	["them"] = "цель",
	["the item first (it's on your item button)"] = "сначала предмет (он на кнопке предмета)",
	["a vendor"] = "торговец",
	["Use the {1}: {2} appears"] = "Использовать {1}: появится {2}",
	["object"] = "объект",
	["it"] = "цель",
	["then kill {1}"] = "затем убить: {1}",
	["Kill {1} for {2}"] = "Убить: {1} (для: {2})",
	["Do {1} for {2}"] = "Выполнить: {1} (для: {2})",
	["(starts a quest)"] = "(начинает задание)",
	["(starts {1})"] = "(начинает: {1})",
	["Use {1} to start the quest"] = "Использовать {1}, чтобы начать задание",
	["Use {1} to start {2}"] = "Использовать {1}, чтобы начать: {2}",
	["Click the item button"] = "Нажмите кнопку предмета",
	["the quest item"] = "предмет задания",
	["the item"] = "предмет",
	["quest {1}"] = "задание {1}",
	["kill {1} on the way"] = "по пути убить: {1}",
	["+{1} more"] = "+{1} ещё",
	["the quest giver"] = "Персонаж с заданием",
	["accept quest"] = "взять задание",
	["accept {1} quests"] = "взять задания ({1})",
	["hand in quest"] = "сдать задание",
	["hand in {1} quests"] = "сдать задания ({1})",
	["hand in and accept"] = "сдать и взять задания",
	["use {1}, then {2}"] = "использовать {1}, затем {2}",
	["{1} at {2}"] = "{2}: {1}",
	["{1} · hand in"] = "{1} · сдать",
	["{1} · accept"] = "{1} · взять",
	["hand in {1} · accept {2}"] = "сдать: {1} · взять: {2}",
	["Accept"] = "Взять", ["Loop"] = "Круг", ["Hand in"] = "Сдать", ["Town"] = "Город", ["Grind"] = "Фарм",
	["Fly"] = "Полёт", ["Boat"] = "Корабль", ["Zeppelin"] = "Дирижабль", ["Hearth"] = "Камень", ["Travel"] = "Путь",
	["Next: {1}"] = "Далее: {1}",
	["here"] = "здесь",
	["Hand in: {1}"] = "Сдать: {1}",
	["{1} for {2}"] = "{1} (для: {2})",
	["(inside {1})"] = "(внутри: {1})",
	["(walks a loop)"] = "(ходит по кругу)",
	["(walks a path)"] = "(ходит по маршруту)",
	["(no exact spot: search near here)"] = "(точного места нет: ищите поблизости)",
	["downstairs"] = "внизу",
	["Downstairs: in a cellar or a lower floor"] = "Внизу: в подвале или на нижнем этаже",
	["downstairs: take the stairs down"] = "внизу: спуститесь по лестнице",
	["upstairs"] = "наверху",
	["Upstairs: on a higher floor"] = "Наверху: на верхнем этаже",
	["upstairs: take the stairs up"] = "наверху: поднимитесь по лестнице",
	["inside"] = "внутри",
	["Inside the dungeon: the arrow goes to its entrance"] = "В подземелье: стрелка ведёт ко входу",
	["inside the dungeon: go in"] = "в подземелье: зайдите внутрь",
	["Welcome to Goldfang"] = "Добро пожаловать в Goldfang",
	["Your next step is always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Ваш следующий шаг всегда в окне гида. Всё остальное находится в окне Details. Заметили проблему? Нажмите Report вверху окна Details.",
	["Your next gold steps are always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Ваши следующие шаги к золоту всегда в окне гида. Всё остальное находится в окне Details. Заметили проблему? Нажмите Report вверху окна Details.",
	["Your route"] = "Ваш маршрут",
	["Fastest: the best quests for your time, to 60"] = "Самый быстрый: лучшие задания за ваше время, до 60 уровня",
	["Every quest: zone by zone, on after 60"] = "Все задания: зона за зоной, и после 60 уровня",
	["Mount money"] = "Деньги на транспорт",
	["Add farm and AH stops when I'm short for my mount"] = "Добавлять остановки для фарма и аукциона, если не хватает на транспорт",
	["The route alone"] = "Только маршрут",
	["Show my mount money and what I'm short"] = "Показывать деньги на транспорт и сколько не хватает",
	["No thanks"] = "Нет, спасибо",
	["Dungeon quests"] = "Задания в подземельях",
	["Help make Goldfang better?"] = "Поможете улучшить Goldfang?",
	["Goldfang plans the route from how long quests really take and how fast mobs die, and its gold advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers combined from 3 or more players are published, never one player's, and never your name."] =
		"Goldfang строит маршрут по тому, сколько на самом деле занимают задания и как быстро гибнут противники, а советы по золоту — по тому, что на самом деле продаётся и что падает с противников. Чем больше игроков делятся данными, тем лучше и то и другое. Публикуются только числа, объединённые от 3 и более игроков, никогда данные одного игрока и никогда ваше имя.",
	["Share everything (recommended)"] = "Делиться всем (рекомендуется)",
	["quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice"] =
		"время заданий и темп боя, а также что и за сколько продалось, добыча и сбор: для маршрута и советов по золоту",
	["Share leveling data only"] = "Делиться только данными прокачки",
	["quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading"] =
		"время заданий, темп боя, ваши пути: то, что ускоряет маршрут, ничего о вашей торговле",
	["Don't share"] = "Не делиться",
	["nothing leaves your PC"] = "ничего не покидает ваш компьютер",
	["Skip"] = "Пропустить",
	["Get the companion"] = "Скачать компаньон",
	["Start"] = "Начать",
	["Pick one for sharing to start (you can change it any time)"] = "Выберите вариант обмена данными, чтобы начать (его можно изменить в любое время)",
	["All of it in Details > Settings later."] = "Всё это можно изменить позже в Details > Settings.",
	["Sharing starts when you install the Goldfang companion (goldfang.gg)."] = "Обмен данными начнётся, когда вы установите приложение-компаньон Goldfang (goldfang.gg).",
	["you're set. Details > Settings changes any of this."] = "всё готово. Любой из этих пунктов можно изменить в Details > Settings.",
	["you're set, and thank you for sharing: the companion picks it up on its next update."] =
		"всё готово, спасибо, что делитесь: приложение-компаньон учтёт это при следующем обновлении.",
	["you're set, and thank you for sharing: it starts once the Goldfang companion is installed (goldfang.gg)."] =
		"всё готово, спасибо, что делитесь: обмен начнётся после установки приложения-компаньона Goldfang (goldfang.gg).",
	["What's new in {1}"] = "Что нового в {1}",
	["What's new"] = "Что нового",
	["Share everything"] = "Делиться всем",
	["Leveling only"] = "Только прокачка",
	["Not now"] = "Не сейчас",
	["Close"] = "Закрыть",
	["Details > Settings > Help shows this again"] = "Details > Settings > Help покажет это снова",
	["Thank you: the companion picks it up on its next update."] = "Спасибо: приложение-компаньон учтёт это при следующем обновлении.",
	["The guide box"] = "Окно гида",
	["This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings."] = "Это окно показывает ваш следующий шаг во время игры. Наведите курсор на любую строку, чтобы узнать больше. Кнопка Details открывает остальной Goldfang, а кнопка с шестерёнкой открывает Settings.",
	["Details"] = "Details",
	["Details holds everything else: your plan, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. If something looks wrong, click Report at the top of Details."] =
		"В окне Details находится всё остальное: ваш план, страница Gold и страницы гида по прокачке. На аукционе рядом открывается панель Goldfang, и без вашего щелчка ничего не происходит. Если что-то выглядит неправильно, нажмите Report вверху окна Details.",
	["Details holds everything else: your goal, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. The Goldfang companion, a small Windows app linked on Details > Today, brings in your auction house's prices after each play session. If something looks wrong, click Report at the top of Details."] =
		"В окне Details находится всё остальное: ваша цель, страница Gold и страницы гида по прокачке. На аукционе рядом открывается панель Goldfang, и без вашего щелчка ничего не происходит. Приложение-компаньон Goldfang, небольшая программа для Windows (ссылка в Details > Today), после каждой игровой сессии добавляет цены вашего аукциона. Если что-то выглядит неправильно, нажмите Report вверху окна Details.",
	["Help"] = "Помощь",
	["The Goldfang companion"] = "Приложение-компаньон Goldfang",
	["Next"] = "Далее",
	["Done"] = "Готово",
	["{1} of {2}"] = "{1} из {2}",
} end

LANG.ptBR = function() return {
	["Repair (gear at {1}%) and sell {2} ({3}) at {4}, {5} yd"] = "Conserte (equipamento a {1}%) e venda {2} ({3}) para {4}, {5} m",
	["Repair (gear at {1}%) at {2}, {3} yd"] = "Conserte (equipamento a {1}%) com {2}, {3} m",
	["Sell {1} ({2}) at {3}, {4} yd"] = "Venda {1} ({2}) para {3}, {4} m",
	[": {1} free"] = ": {1} livre",
	["{1} gray"] = "{1} item cinza",
	["{1} grays"] = "{1} itens cinza",
	["{1} bag slot"] = "{1} espaço de bolsa",
	["{1} bag slots"] = "{1} espaços de bolsa",
	["{1} AH item"] = "{1} item para o leilão",
	["{1} AH items"] = "{1} itens para o leilão",
	["Mail {1} to {2} (~{3}) at the mailbox, {4} yd"] = "Envie {1} para {2} (~{3}) na caixa de correio, {4} m",
	["{1} left"] = "Resta {1}",
	[": sell {1} at the next vendor"] = ": venda {1} ao próximo comerciante",
	["Ammo low ({1}) · {2}, {3} yd"] = "Pouca munição ({1}) · {2}, {3} m",
	["Food low ({1}) · {2}, {3} yd"] = "Pouca comida ({1}) · {2}, {3} m",
	["Get the book {1} from {2}: {3} {4} ({5}/{6})"] = "Pegue {1} com {2}: {3} {4} ({5}/{6})",
	["Get the book {1}: {2} {3} ({4}/{5})"] = "Pegue {1}: {2} {3} ({4}/{5})",
	["{1} {2} ({3}/{4}) comes from a quest"] = "{1} {2} ({3}/{4}) vem de uma missão",
	["Train {1} {2} ({3}/{4})"] = "Aprenda {1} {2} ({3}/{4})",
	["{1}: train {2} here"] = "{1}: aprenda {2} aqui",
	["{1} {2}/{3}: {4} takes it to {5}."] = "{1} {2}/{3}: {4} leva até {5}.",
	["the trainer"] = "o instrutor",
	["Click: the arrow to the trainer."] = "Clique: a seta até o instrutor.",

	["Take {1} again"] = "Aceitar {1} de novo",
	["Failed: abandon it and take it again"] = "Falhou: abandone-a e aceite-a de novo",
	["Accept {1}"] = "Aceitar: {1}",
	["Accept {1} (for later)"] = "Aceitar: {1} (para depois)",
	["Hand in {1}"] = "Entregar: {1}",
	["Do {1}"] = "Fazer: {1}",
	["Kill {1}"] = "Matar {1}",
	["Find {1}"] = "Encontrar {1}",
	["Use {1}"] = "Usar {1}",
	["Loot {1}"] = "Saquear {1}",
	["Collect {1}"] = "Coletar {1}",
	["Get {1}"] = "Obter {1}",
	["Buy {1}"] = "Comprar {1}",
	["{1} at the auction house (~{2})"] = "{1} na casa de leilões (~{2})",
	["Loot {1} first"] = "Saquear primeiro {1}",
	["Take {1} from your bank"] = "Retirar {1} do seu banco",
	["Get {1} from your mail"] = "Pegar {1} no seu correio",
	["{1} has {2}"] = "{1} tem {2}",
	["the bank"] = "o banco",
	["the mailbox"] = "a caixa de correio",
	["Get {1} first"] = "Obter primeiro {1}",
	["from {1}"] = "de {1}",
	["to {1}"] = "para {1}",
	["for {1}"] = "para {1}",
	["do it in {1}"] = "feita em {1}",
	["a group quest: bring help or leave it"] = "uma missão de grupo: leve ajuda ou deixe-a de lado",
	["level {1}, may be too hard"] = "nível {1}, pode ser difícil demais",
	["(part {1})"] = "(parte {1})",
	["(group of {1})"] = "(grupo de {1})",
	["(group quest)"] = "(missão de grupo)",
	["({1} min left!)"] = "(faltam {1} min!)",
	["(timed: {1} min)"] = "(com tempo: {1} min)",
	["(escort)"] = "(escolta)",
	["(for later)"] = "(para depois)",
	["Use {1} on {2}, then hand in {3}"] = "Usar {1} em {2} e depois entregar {3}",
	["them"] = "o alvo",
	["the item first (it's on your item button)"] = "o item primeiro (está no seu botão de item)",
	["a vendor"] = "um vendedor",
	["Use the {1}: {2} appears"] = "Usar {1}: {2} aparece",
	["object"] = "objeto",
	["it"] = "o alvo",
	["then kill {1}"] = "depois matar {1}",
	["Kill {1} for {2}"] = "Matar {1} para {2}",
	["Do {1} for {2}"] = "Fazer {1} para {2}",
	["(starts a quest)"] = "(inicia uma missão)",
	["(starts {1})"] = "(inicia {1})",
	["Use {1} to start the quest"] = "Usar {1} para iniciar a missão",
	["Use {1} to start {2}"] = "Usar {1} para iniciar {2}",
	["Click the item button"] = "Clique no botão de item",
	["the quest item"] = "o item de missão",
	["the item"] = "o item",
	["quest {1}"] = "missão {1}",
	["kill {1} on the way"] = "matar {1} no caminho",
	["+{1} more"] = "+{1} outros",
	["the quest giver"] = "Quem dá a missão",
	["accept quest"] = "aceitar missão",
	["accept {1} quests"] = "aceitar {1} missões",
	["hand in quest"] = "entregar missão",
	["hand in {1} quests"] = "entregar {1} missões",
	["hand in and accept"] = "entregar e aceitar",
	["use {1}, then {2}"] = "usar {1} e depois {2}",
	["{1} at {2}"] = "{2}: {1}",
	["{1} · hand in"] = "{1} · entregar",
	["{1} · accept"] = "{1} · aceitar",
	["hand in {1} · accept {2}"] = "entregar {1} · aceitar {2}",
	["Accept"] = "Aceitar", ["Loop"] = "Rodada", ["Hand in"] = "Entregar", ["Town"] = "Cidade", ["Grind"] = "Farmar",
	["Fly"] = "Voar", ["Boat"] = "Barco", ["Zeppelin"] = "Zepelim", ["Hearth"] = "Pedra de Regresso", ["Travel"] = "Viagem",
	["Next: {1}"] = "Depois: {1}",
	["here"] = "aqui",
	["Hand in: {1}"] = "Entregar: {1}",
	["{1} for {2}"] = "{1} para {2}",
	["(inside {1})"] = "(dentro de {1})",
	["(walks a loop)"] = "(faz uma ronda)",
	["(walks a path)"] = "(percorre um caminho)",
	["(no exact spot: search near here)"] = "(sem local exato: procure por aqui)",
	["downstairs"] = "embaixo",
	["Downstairs: in a cellar or a lower floor"] = "Embaixo: em um porão ou andar inferior",
	["downstairs: take the stairs down"] = "embaixo: desça as escadas",
	["upstairs"] = "em cima",
	["Upstairs: on a higher floor"] = "Em cima: em um andar superior",
	["upstairs: take the stairs up"] = "em cima: suba as escadas",
	["inside"] = "dentro",
	["Inside the dungeon: the arrow goes to its entrance"] = "Dentro da masmorra: a seta aponta para a entrada",
	["inside the dungeon: go in"] = "dentro da masmorra: entre",
	["Welcome to Goldfang"] = "Bem-vindo ao Goldfang",
	["Your next step is always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Seu próximo passo está sempre na janela do guia. Todo o resto fica em Details. Viu um problema? Clique em Report no topo de Details.",
	["Your next gold steps are always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."] = "Seus próximos passos para ganhar ouro estão sempre na janela do guia. Todo o resto fica em Details. Viu um problema? Clique em Report no topo de Details.",
	["Your route"] = "Sua rota",
	["Fastest: the best quests for your time, to 60"] = "Mais rápida: as melhores missões para o seu tempo, até o nível 60",
	["Every quest: zone by zone, on after 60"] = "Todas as missões: zona por zona, também depois do nível 60",
	["Mount money"] = "Dinheiro da montaria",
	["Add farm and AH stops when I'm short for my mount"] = "Adicionar paradas de farm e leilão quando faltar dinheiro para a montaria",
	["The route alone"] = "Só a rota",
	["Show my mount money and what I'm short"] = "Mostrar meu dinheiro da montaria e quanto falta",
	["No thanks"] = "Não, obrigado",
	["Dungeon quests"] = "Missões de masmorra",
	["Help make Goldfang better?"] = "Quer ajudar a melhorar o Goldfang?",
	["Goldfang plans the route from how long quests really take and how fast mobs die, and its gold advice from what really sells and what mobs drop. The more players share, the better both get. Only numbers combined from 3 or more players are published, never one player's, and never your name."] =
		"O Goldfang planeja a rota pelo tempo que as missões realmente levam e pela rapidez com que os inimigos morrem, e as dicas de ouro pelo que realmente vende e pelo que os inimigos deixam cair. Quanto mais jogadores compartilham, melhores ficam os dois. Só são publicados números combinados de 3 ou mais jogadores, nunca os de um só jogador e nunca o seu nome.",
	["Share everything (recommended)"] = "Compartilhar tudo (recomendado)",
	["quest times and kill pace, plus what sold and for how much, drops and gathering: the route and the gold advice"] =
		"tempos de missão e ritmo de combate, além do que vendeu e por quanto, saques e coleta: para a rota e as dicas de ouro",
	["Share leveling data only"] = "Compartilhar só dados de evolução",
	["quest times, kill pace, the ways you walk: what makes the route faster, nothing about your trading"] =
		"tempos de missão, ritmo de combate, seus caminhos: o que deixa a rota mais rápida, nada sobre o seu comércio",
	["Don't share"] = "Não compartilhar",
	["nothing leaves your PC"] = "nada sai do seu PC",
	["Skip"] = "Pular",
	["Get the companion"] = "Obter o companheiro",
	["Start"] = "Começar",
	["Pick one for sharing to start (you can change it any time)"] = "Escolha uma opção de compartilhamento para começar (você pode mudá-la quando quiser)",
	["All of it in Details > Settings later."] = "Tudo isso pode ser mudado depois em Details > Settings.",
	["Sharing starts when you install the Goldfang companion (goldfang.gg)."] = "O compartilhamento começa quando você instala o aplicativo companheiro do Goldfang (goldfang.gg).",
	["you're set. Details > Settings changes any of this."] = "tudo pronto. Em Details > Settings você muda qualquer parte disso.",
	["you're set, and thank you for sharing: the companion picks it up on its next update."] =
		"tudo pronto, e obrigado por compartilhar: o aplicativo companheiro vai usar isso na próxima atualização.",
	["you're set, and thank you for sharing: it starts once the Goldfang companion is installed (goldfang.gg)."] =
		"tudo pronto, e obrigado por compartilhar: começa assim que o aplicativo companheiro do Goldfang for instalado (goldfang.gg).",
	["What's new in {1}"] = "Novidades da versão {1}",
	["What's new"] = "Novidades",
	["Share everything"] = "Compartilhar tudo",
	["Leveling only"] = "Só evolução",
	["Not now"] = "Agora não",
	["Close"] = "Fechar",
	["Details > Settings > Help shows this again"] = "Details > Settings > Help mostra isto de novo",
	["Thank you: the companion picks it up on its next update."] = "Obrigado: o aplicativo companheiro vai usar isso na próxima atualização.",
	["The guide box"] = "A janela do guia",
	["This box shows your next step while you play. Hover over any line to see more about it. The Details button opens the rest of Goldfang, and the gear button opens Settings."] = "Esta janela mostra seu próximo passo enquanto você joga. Passe o mouse sobre qualquer linha para ver mais. O botão Details abre o resto do Goldfang, e o botão de engrenagem abre Settings.",
	["Details"] = "Details",
	["Details holds everything else: your plan, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. If something looks wrong, click Report at the top of Details."] =
		"Em Details fica todo o resto: seu plano, a página Gold e as páginas do guia de evolução. Na casa de leilões, o painel do Goldfang abre ao lado, e nada acontece sem o seu clique. Se algo parecer errado, clique em Report no topo de Details.",
	["Details holds everything else: your goal, the Gold page and the leveling guide's pages. At the auction house, Goldfang's panel opens beside it, and nothing happens unless you click. The Goldfang companion, a small Windows app linked on Details > Today, brings in your auction house's prices after each play session. If something looks wrong, click Report at the top of Details."] =
		"Em Details fica todo o resto: sua meta, a página Gold e as páginas do guia de evolução. Na casa de leilões, o painel do Goldfang abre ao lado, e nada acontece sem o seu clique. O aplicativo companheiro do Goldfang, um pequeno programa para Windows com link em Details > Today, adiciona após cada sessão de jogo os preços da sua casa de leilões. Se algo parecer errado, clique em Report no topo de Details.",
	["Help"] = "Ajuda",
	["The Goldfang companion"] = "O aplicativo companheiro do Goldfang",
	["Next"] = "Próximo",
	["Done"] = "Concluído",
	["{1} of {2}"] = "{1} de {2}",
} end

-- the client's language's table, built once at load, and the others let go: the languages not used are never kept in
-- memory (the five were ~110 KB as code; an English client keeps none). The client's language doesn't change in a session
local words
do
	local l = GetLocale and GetLocale() or "enUS"
	local make = LANG[ALIAS[l] or l]
	words = make and make() or false
	LANG, ALIAS = nil, nil
end

-- s in the client's language (s itself when there's no translation)
function ns.T(s)
	return words and words[s] or s
end
-- the same with values: ns.TF("Kill {1} for {2}", mob, item)
local fillArgs
local function fill(i) local v = fillArgs[tonumber(i)]; return v ~= nil and tostring(v) or "" end
function ns.TF(s, ...)
	s = words and words[s] or s
	fillArgs = { ... }
	local out = s:gsub("{(%d)}", fill)
	fillArgs = nil
	return out
end
-- (tests: the client's language's words, nil on English)
ns.LocaleWords = function() return words or nil end

-- ---------------------------------------------------------------- the names
-- GoldfangDB.names = { loc, q = { [questID] = title }, i = { [itemID] = name }, nq, ni }: the game's names in the
-- client's language, kept for the next session; a new language starts it again. At most NAMES_MAX of each (past that the
-- list starts again). NPC names are Activity.lua's GoldfangDB.npcNames (ns.NpcTargetName), cleared with a new language too
local NAMES_MAX = { q = 3000, i = 2000 }
local ASKED_MAX = 2000   -- (this session's requests to the game, each id once)
local asked, askedN = { q = {}, i = {} }, 0
local version = 0        -- (a name learned: ns.LocalNamesVersion, for what's kept by name)

local function store()
	local db = ns.db
	if not db then return nil end
	local s = db.names
	local loc = GetLocale and GetLocale() or "enUS"
	if type(s) ~= "table" or s.loc ~= loc then
		if type(s) == "table" and s.loc ~= loc then db.npcNames, db.npcNamesN = nil, nil end   -- (another language's)
		s = { loc = loc, q = {}, i = {}, nq = 0, ni = 0 }
		db.names = s
	end
	return s
end
local function plain(v) return type(v) == "string" and not secret(v) and v ~= "" end

local retitleDue = false
local function learned()
	version = version + 1
	if retitleDue or not (C_Timer and C_Timer.After) then return end
	retitleDue = true
	-- (a burst of names, a quest list loading: the guide's words made again once, ns.GuideRetitleSoon)
	C_Timer.After(1, function()
		retitleDue = false
		if ns.GuideRetitleSoon then pcall(ns.GuideRetitleSoon) end
	end)
end
local function put(kind, id, name)
	if type(id) ~= "number" or not plain(name) or english() then return false end
	local s = store()
	if not s then return false end
	local t = s[kind]
	if t[id] == name then return false end
	local nk = "n" .. kind
	if t[id] == nil then
		s[nk] = (s[nk] or 0) + 1
		if s[nk] > NAMES_MAX[kind] then t = {}; s[kind] = t; s[nk] = 1 end
	end
	t[id] = name
	learned()
	return true
end
ns.LocalNamePut = put   -- (tests)
local function ask(kind, id)
	if asked[kind][id] then return false end
	askedN = askedN + 1
	if askedN > ASKED_MAX then asked, askedN = { q = {}, i = {} }, 1 end
	asked[kind][id] = true
	return true
end

local function gameTitle(id)
	local f = C_QuestLog and C_QuestLog.GetTitleForQuestID
	if not f then return nil end
	local ok, t = pcall(f, id)
	return ok and plain(t) and t or nil
end
local function gameItem(id)
	local f = C_Item and C_Item.GetItemNameByID
	if not f then return nil end
	local ok, n = pcall(f, id)
	return ok and plain(n) and n or nil
end

-- a quest's title in the client's language: the game's once known (asked for once a session), else `en`, the quest
-- data's English one. On an English client, `en` without a look
function ns.LocalQuest(id, en)
	if not id or english() then return en end
	local s = store()
	local v = s and s.q[id]
	if v then return v end
	if not ask("q", id) then return en end
	local t = gameTitle(id)
	if t then put("q", id, t); return t end
	-- (not loaded yet: the game sends QUEST_DATA_LOAD_RESULT when it is, below)
	local req = C_QuestLog and C_QuestLog.RequestLoadQuestByID
	if req then pcall(req, id) end
	return en
end
-- an item's name the same way (GET_ITEM_INFO_RECEIVED when the game has fetched it)
function ns.LocalItem(id, en)
	if not id or english() then return en end
	local s = store()
	local v = s and s.i[id]
	if v then return v end
	if not ask("i", id) then return en end
	local n = gameItem(id)
	if n then put("i", id, n); return n end
	local req = C_Item and C_Item.RequestLoadItemDataByID
	if req then pcall(req, id) end
	return en
end
-- an NPC's name as the game showed it to you (Activity.lua learns them from the units you target, mouse over, see the
-- nameplates of and talk to), else `en`
-- (one shown in English for want of its name is watched for: once you see them, the guide's words are made again,
-- ns.LocalNpcSeen. At most WANTED_MAX at a time)
local npcWanted, npcWantedN, WANTED_MAX = {}, 0, 500
function ns.LocalNpc(id, en)
	if not id or english() then return en end
	local n = (ns.npcNames and ns.npcNames[id]) or (ns.db and type(ns.db.npcNames) == "table" and ns.db.npcNames[id])
	if not n and en and not npcWanted[id] then
		npcWantedN = npcWantedN + 1
		if npcWantedN > WANTED_MAX then npcWanted, npcWantedN = {}, 1 end
		npcWanted[id] = true
	end
	return n or en
end
-- Activity.lua: the game has just named this NPC to you for the first time (what's read by name is read again,
-- ns.LocalNamesVersion; the guide's words made again only when a step shows them in English)
function ns.LocalNpcSeen(id)
	version = version + 1
	if id and npcWanted[id] then
		npcWanted[id] = nil
		learned()
	end
end
-- what's known already, nothing asked of the game: { kind "n"|"i"|"q", id } -> name or nil (ObjectiveTargets' second
-- way to read an objective's text)
function ns.LocalKnown(kind, id)
	if not id or english() then return nil end
	if kind == "n" then return ns.LocalNpc(id, nil) end
	local s = ns.db and ns.db.names
	local t = s and s.loc == (GetLocale and GetLocale()) and s[kind]
	return t and t[id] or nil
end
function ns.LocalNamesVersion() return version end

-- a zone's name as the game says it (the quest data's zones are the game's area ids: C_Map.GetAreaInfo, else the
-- name of the map when no other area of the data shares it), else the quest data's English one. Kept for the session
local zoneShown, zoneFor = {}, nil
function ns.ZoneShown(area)
	local en = ns.ZoneName and ns.ZoneName(area)
	if not area or english() then return en end
	local q = ns.qdb
	if zoneFor ~= q then zoneShown, zoneFor = {}, q end
	local v = zoneShown[area]
	if v == nil then
		v = false
		local get = C_Map and C_Map.GetAreaInfo
		if get then
			local ok, n = pcall(get, area)
			if ok and plain(n) then v = n end
		end
		local maps = q and q.maps
		local m = not v and maps and maps[area]
		if m and C_Map and C_Map.GetMapInfo then
			local shared = false
			for a, mm in pairs(maps) do if mm == m and a ~= area then shared = true; break end end
			local ok, info = pcall(C_Map.GetMapInfo, m)
			if not shared and ok and type(info) == "table" and plain(info.name) then v = info.name end
		end
		zoneShown[area] = v
	end
	return v or en
end

-- ---------------------------------------------------------------- learning the names
local function onEvent(_, event, a1, a2)
	if english() or not ns.db then return end
	if event == "QUEST_DATA_LOAD_RESULT" then
		if type(a1) == "number" and not secret(a1) and asked.q[a1] and a2 ~= false then
			local t = gameTitle(a1)
			if t then put("q", a1, t) end
		end
	elseif event == "GET_ITEM_INFO_RECEIVED" then
		if type(a1) == "number" and not secret(a1) and asked.i[a1] and a2 ~= false then
			local n = gameItem(a1)
			if n then put("i", a1, n) end
		end
	elseif event == "QUEST_ACCEPTED" then
		-- (the quest's id: the second value on clients that give the log's index first)
		local id = type(a2) == "number" and a2 or a1
		if type(id) == "number" and not secret(id) then
			local t = gameTitle(id)
			if t then put("q", id, t) end
		end
	elseif event == "QUEST_DETAIL" or event == "QUEST_PROGRESS" or event == "QUEST_COMPLETE" then
		local id = GetQuestID and GetQuestID()
		local t = GetTitleText and GetTitleText()
		if type(id) == "number" and id > 0 and not secret(id) then put("q", id, t) end
	elseif event == "GOSSIP_SHOW" then
		local G = C_GossipInfo
		for _, list in ipairs({ G and G.GetAvailableQuests and G.GetAvailableQuests() or {},
			G and G.GetActiveQuests and G.GetActiveQuests() or {} }) do
			for _, q in ipairs(list) do
				if type(q) == "table" and type(q.questID) == "number" and not secret(q.questID) then put("q", q.questID, q.title) end
			end
		end
	end
end
local lf = CreateFrame("Frame")
for _, e in ipairs({ "QUEST_DATA_LOAD_RESULT", "GET_ITEM_INFO_RECEIVED", "QUEST_ACCEPTED", "QUEST_DETAIL", "QUEST_PROGRESS",
	"QUEST_COMPLETE", "GOSSIP_SHOW" }) do
	pcall(lf.RegisterEvent, lf, e)
end
lf:SetScript("OnEvent", function(...) pcall(onEvent, ...) end)
