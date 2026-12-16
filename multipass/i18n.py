"""Traductions. La clé est le texte français ; les champs {x} sont repris tels quels."""
import json

LANGUAGES = {"fr": "Français", "en": "English", "hi": "हिन्दी"}
LOCALES = {"fr": "fr_FR", "en": "en_GB", "hi": "hi_IN"}
current = "fr"


def tr(text, **fields):
    if current != "fr":
        text = TEXTS[text][0 if current == "en" else 1]
    return text.format(**fields) if fields else text


def read_settings(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_setting(path, key, value):
    path.write_text(json.dumps({**read_settings(path), key: value}), encoding="utf-8")


def choose(path, system):
    """Langue enregistrée, sinon celle du système, sinon l'anglais."""
    global current
    code = read_settings(path).get("langue") or system[:2]
    current = code if code in LANGUAGES else "en"
    return current


# français : (anglais, hindi)
TEXTS = {
    # fenêtre principale
    "Langue": ("Language", "भाषा"),
    "Côté du carton (mm)": ("Card side (mm)", "कार्ड की भुजा (मिमी)"),
    "Importer des photos…": ("Import photos…", "फ़ोटो आयात करें…"),
    "Séances": ("Sessions", "सत्र"),
    "Scinder au carton choisi": ("Split at selected card", "चुने हुए कार्ड से अलग करें"),
    "Le carton sélectionné et les suivants forment une nouvelle séance":
        ("The selected card and those after it form a new session", "चुना हुआ कार्ड और उसके बाद वाले कार्ड नया सत्र बनाते हैं"),
    "Fusionner avec la précédente": ("Merge with previous", "पिछले सत्र में मिलाएँ"),
    "Supprimer la séance": ("Delete session", "सत्र हटाएँ"),
    "Exporter tout en CSV…": ("Export all to CSV…", "सब CSV में निर्यात करें…"),
    "Sauvegarder la base…": ("Back up database…", "डेटाबेस का बैकअप लें…"),
    "Cartons": ("Cards", "कार्ड"),
    "Compte rendu": ("Report", "रिपोर्ट"),
    "Impacts cumulés": ("All shots", "सभी निशाने"),
    "Progression": ("Progress", "प्रगति"),
    "Importe des photos, ou choisis une séance à gauche.":
        ("Import photos, or pick a session on the left.", "फ़ोटो आयात करें, या बाईं ओर से कोई सत्र चुनें।"),
    # édition du carton
    "Déplacer (D)": ("Move (D)", "खिसकाएँ (D)"),
    "Ajouter (A)": ("Add (A)", "जोड़ें (A)"),
    "Retirer (R)": ("Remove (R)", "हटाएँ (R)"),
    "Annuler (⌘Z)": ("Undo (⌘Z)", "पूर्ववत करें (⌘Z)"),
    "Carton d'essai (hors score)": ("Sighter card (not scored)", "अभ्यास कार्ड (स्कोर में नहीं)"),
    "Heure": ("Time", "समय"),
    "Plombs tirés": ("Pellets fired", "चलाए गए छर्रे"),
    "Afficher les impacts": ("Show shots", "निशाने दिखाएँ"),
    "Contrôler le calibrage": ("Check calibration", "कैलिब्रेशन जाँचें"),
    "Valider ce carton ✓": ("Validate this card ✓", "इस कार्ड की पुष्टि करें ✓"),
    "Ce sont deux cartons différents": ("These are two different cards", "ये दो अलग कार्ड हैं"),
    "Pivoter de 90°": ("Rotate 90°", "90° घुमाएँ"),
    "Relancer la détection": ("Run detection again", "पहचान दोबारा चलाएँ"),
    "Voir la photo d'origine": ("View original photo", "मूल फ़ोटो देखें"),
    "Supprimer ce carton": ("Delete this card", "यह कार्ड हटाएँ"),
    "Clic droit : retirer\nZoom : molette, pincement ou + / − · glisser le fond pour se déplacer\nImpact sélectionné : "
    "flèches (0,1 mm), Maj+flèches (1 mm), Suppr\nOrange : à vérifier\nAprès avoir changé « Plombs tirés » : relancer la détection":
        ("Right click: remove\nZoom: wheel, pinch or + / − · drag the background to pan\nSelected shot: arrows (0.1 mm), "
         "Shift+arrows (1 mm), Del\nOrange: please check\nAfter changing “Pellets fired”: run detection again",
         "राइट क्लिक: हटाएँ\nज़ूम: माउस व्हील, पिंच या + / − · खिसकाने के लिए पृष्ठभूमि को खींचें\nचुना हुआ निशाना: तीर कुंजियाँ (0.1 मिमी), "
         "Shift+तीर (1 मिमी), Delete\nनारंगी: जाँच लें\n“चलाए गए छर्रे” बदलने के बाद: पहचान दोबारा चलाएँ"),
    "Touche -": ("Key -", "कुंजी -"),
    "Touche +": ("Key +", "कुंजी +"),
    "Zoom −": ("Zoom −", "ज़ूम −"),
    "Zoom +": ("Zoom +", "ज़ूम +"),
    "Ajuster": ("Fit", "फ़िट करें"),
    "Image entière (touche 0)": ("Whole image (key 0)", "पूरी तस्वीर (कुंजी 0)"),
    "Couleurs": ("Colour", "रंगीन"),
    "Gris": ("Greyscale", "ग्रेस्केल"),
    "Négatif": ("Negative", "नेगेटिव"),
    "Fausses couleurs": ("False colour", "कृत्रिम रंग"),
    "Niveaux auto": ("Auto levels", "स्वतः लेवल"),
    "Réinitialiser": ("Reset", "रीसेट"),
    "Noir {b} · Neutre {n} · Blanc {w}": ("Black {b} · Neutral {n} · White {w}", "काला {b} · मध्य {n} · सफ़ेद {w}"),
    # séance
    "Titre": ("Title", "शीर्षक"),
    "Arme": ("Gun", "हथियार"),
    "Plomb": ("Pellet", "छर्रा"),
    "Notes": ("Notes", "टिप्पणी"),
    "Carton (mm)": ("Card (mm)", "कार्ड (मिमी)"),
    "Distance (m)": ("Distance (m)", "दूरी (मी)"),
    "Calibre (mm)": ("Calibre (mm)", "कैलिबर (मिमी)"),
    "Exporter en PDF…": ("Export to PDF…", "PDF में निर्यात करें…"),
    "Séances cumulées": ("Sessions included", "शामिल सत्र"),
    "Toutes": ("All", "सभी"),
    "Aucune": ("None", "कोई नहीं"),
    "Séance courante": ("Current session", "मौजूदा सत्र"),
    "Carte de chaleur": ("Heat map", "हीट मैप"),
    "Sur cible ISSF": ("On ISSF target", "ISSF टारगेट पर"),
    " · {n} pl.": (" · {n} sh.", " · {n} छर्रे"),
    "Aucun impact : coche au moins une séance.": ("No shots: tick at least one session.", "कोई निशाना नहीं: कम से कम एक सत्र चुनें।"),
    "{s} séance(s) · {n} plombs · moyenne {card:.2f} (ISSF {issf:.2f}) · dérive {drift:.1f} mm à {clock} · R50 {r50:.1f} mm":
        ("{s} session(s) · {n} shots · average {card:.2f} (ISSF {issf:.2f}) · offset {drift:.1f} mm at {clock} · R50 {r50:.1f} mm",
         "{s} सत्र · {n} निशाने · औसत {card:.2f} (ISSF {issf:.2f}) · विचलन {drift:.1f} मिमी, {clock} दिशा · R50 {r50:.1f} मिमी"),
    "Distances ou cartons différents : groupement peu comparable.":
        ("Different distances or cards: groups are hard to compare.", "दूरी या कार्ड अलग हैं: ग्रुप की तुलना भरोसेमंद नहीं।"),
    "Scinder": ("Split", "अलग करें"),
    "Choisis le premier carton de la seconde séance (pas le premier de la liste).":
        ("Select the first card of the second session (not the first in the list).",
         "दूसरे सत्र का पहला कार्ड चुनें (सूची का पहला नहीं)।"),
    "Fusionner": ("Merge", "मिलाएँ"),
    "Pas de séance antérieure le même jour.": ("No earlier session on the same day.", "उसी दिन का कोई पहले का सत्र नहीं है।"),
    "Rattacher ces cartons à la séance précédente du même jour ?":
        ("Move these cards into the previous session of the same day?", "इन कार्डों को उसी दिन के पिछले सत्र में जोड़ें?"),
    "{n} plombs · moy. {mean:.2f}": ("{n} shots · avg {mean:.2f}", "{n} निशाने · औसत {mean:.2f}"),
    " · ⧉ doublon ?": (" · ⧉ duplicate?", " · ⧉ दोहराव?"),
    "{flag}  Carton {n} · {time}\n     {count}/{expected} impacts{twin}":
        ("{flag}  Card {n} · {time}\n     {count}/{expected} shots{twin}",
         "{flag}  कार्ड {n} · {time}\n     {count}/{expected} निशाने{twin}"),
    "<b>{n} impacts</b> sur {expected}": ("<b>{n} shots</b> of {expected}", "<b>{expected} में से {n} निशाने</b>"),
    "Compte différent : à corriger.": ("Count does not match: please fix.", "गिनती मेल नहीं खाती: ठीक करें।"),
    "Carton : <b>{total}</b> ({dec:.1f})": ("Card: <b>{total}</b> ({dec:.1f})", "कार्ड: <b>{total}</b> ({dec:.1f})"),
    "Éq. ISSF : <b>{total}</b> ({dec:.1f})": ("ISSF eq.: <b>{total}</b> ({dec:.1f})", "ISSF तुल्य: <b>{total}</b> ({dec:.1f})"),
    "Dérive : {drift:.1f} mm à {clock}": ("Offset: {drift:.1f} mm at {clock}", "विचलन: {drift:.1f} मिमी, {clock} दिशा"),
    "sans note": ("manual", "हाथ से जोड़ा"),
    "confiance {c:.0%}": ("confidence {c:.0%}", "विश्वास {c:.0%}"),
    "Calibrage degré 2 : {a:.2f} → {b:.2f} mm": ("Degree-2 calibration: {a:.2f} → {b:.2f} mm", "द्विघात कैलिब्रेशन: {a:.2f} → {b:.2f} मिमी"),
    "Centre sur la photo : {x:.0f} × {y:.0f} px": ("Centre on photo: {x:.0f} × {y:.0f} px", "फ़ोटो में केंद्र: {x:.0f} × {y:.0f} px"),
    "Heure reprise du fichier : vérifie-la.": ("Time taken from the file: check it.", "समय फ़ाइल से लिया गया है: जाँच लें।"),
    # boîtes de dialogue
    "Confirmer": ("Confirm", "पुष्टि करें"),
    "Oui": ("Yes", "हाँ"),
    "Non": ("No", "नहीं"),
    "Remplacer les impacts actuels par une nouvelle détection ?":
        ("Replace the current shots with a new detection?", "मौजूदा निशानों को नई पहचान से बदलें?"),
    "Photo d'origine": ("Original photo", "मूल फ़ोटो"),
    "Supprimer définitivement ce carton ?": ("Permanently delete this card?", "यह कार्ड हमेशा के लिए हटाएँ?"),
    "Supprimer définitivement cette séance et ses photos ?":
        ("Permanently delete this session and its photos?", "यह सत्र और इसकी फ़ोटो हमेशा के लिए हटाएँ?"),
    "Photos des cartons": ("Card photos", "कार्ड की फ़ोटो"),
    "Analyse des cartons…": ("Analysing cards…", "कार्डों का विश्लेषण…"),
    "Photo de {time} : {what}.": ("Photo taken at {time}: {what}.", "{time} की फ़ोटो: {what}।"),
    "Import": ("Import", "आयात"),
    "Exporter": ("Export", "निर्यात"),
    "Sauvegarder": ("Back up", "बैकअप"),
    "Compte rendu {date}.pdf": ("Shooting report {date}.pdf", "शूटिंग रिपोर्ट {date}.pdf"),
    "{name} : déjà importée.": ("{name}: already imported.", "{name}: पहले ही आयात हो चुकी है।"),
    "{name} : illisible ({error}).": ("{name}: unreadable ({error}).", "{name}: पढ़ी नहीं जा सकी ({error})।"),
    "Visuel noir introuvable : photographie le carton de face, en entier.":
        ("Black aiming mark not found: photograph the whole card, face on.",
         "काला निशाना क्षेत्र नहीं मिला: पूरे कार्ड की सामने से फ़ोटो लें।"),
    "Anneaux trop peu lisibles pour le calibrage.": ("Rings not readable enough for calibration.", "कैलिब्रेशन के लिए घेरे साफ़ नहीं दिख रहे।"),
    "Recalage impossible (ombre, reflet, carton coupé ou plié) : reprends la photo sans ombre portée.":
        ("Could not align the card (shadow, glare, cropped or bent card): retake the photo without shadows.",
         "कार्ड संरेखित नहीं हो सका (परछाईं, चमक, कटा या मुड़ा कार्ड): बिना परछाईं के दोबारा फ़ोटो लें।"),
    # progression
    "Moyenne par plomb (carton)": ("Average per shot (card)", "प्रति निशाना औसत (कार्ड)"),
    "Moyenne par plomb (équivalent ISSF)": ("Average per shot (ISSF equivalent)", "प्रति निशाना औसत (ISSF तुल्य)"),
    "Dérive du point moyen (mm)": ("Offset of mean point of impact (mm)", "औसत बिंदु का विचलन (मिमी)"),
    "Groupement R50 (mm) : plus bas = mieux": ("Group size R50 (mm): lower is better", "ग्रुप R50 (मिमी): कम = बेहतर"),
    # doublons
    "probable": ("Likely", "संभावित"),
    "possible": ("Possible", "शायद"),
    "j": ("d", "दिन"),
    "Doublon {level} du carton {rank} ({when}) : {common}/{of} impacts superposés, écart {gap}, scores {a} / {b}":
        ("{level} duplicate of card {rank} ({when}): {common}/{of} shots overlap, {gap} apart, scores {a} / {b}",
         "कार्ड {rank} ({when}) का {level} दोहराव: {of} में से {common} निशाने एक जैसे, अंतर {gap}, स्कोर {a} / {b}"),
    # notation et analyse
    "{h} h": ("{h} o'clock", "{h} बजे"),
    "haut": ("top", "ऊपर"),
    "bas": ("bottom", "नीचे"),
    "gauche": ("left", "बाईं ओर"),
    "droite": ("right", "दाईं ओर"),
    "{v} à {h}": ("{v} {h}", "{v} {h}"),
    "Moins de 10 impacts : les tendances ne sont pas fiables.": ("Fewer than 10 shots: trends are not reliable.", "10 से कम निशाने: रुझान भरोसेमंद नहीं।"),
    "Dérive réelle de {drift:.1f} mm vers le {dir} ({clock}). Pour recentrer, déplace les impacts de {x:.0f} mm vers la {h} "
    "et {y:.0f} mm vers le {v} (réglage des organes de visée ou de la prise de visée).":
        ("Real offset of {drift:.1f} mm towards {dir} ({clock}). To recentre, move the shots {x:.0f} mm {h} and {y:.0f} mm "
         "towards the {v} (adjust your sights or your sight picture).",
         "{dir} की ओर {drift:.1f} मिमी का वास्तविक विचलन ({clock})। केंद्र में लाने के लिए निशानों को {x:.0f} मिमी {h} और "
         "{y:.0f} मिमी {v} ले जाएँ (साइट या साइट पिक्चर ठीक करें)।"),
    "Pas de dérive démontrée : le point moyen reste dans le bruit du groupement. Ne touche pas à la visée.":
        ("No proven offset: the mean point stays within the noise of the group. Leave your sights alone.",
         "कोई प्रमाणित विचलन नहीं: औसत बिंदु ग्रुप के फैलाव के भीतर है। साइट न बदलें।"),
    "Groupement recentré : {gain:+.1f} points sur le carton. ": ("Recentred group: {gain:+.1f} points on the card. ", "ग्रुप को केंद्र में रखने पर: कार्ड पर {gain:+.1f} अंक। "),
    "Le réglage est le premier levier.": ("Sight adjustment is the first lever.", "सबसे पहले साइट समायोजन सुधारें।"),
    "Le levier est la dispersion, pas le réglage.": ("Work on the spread, not on the sights.", "सुधार फैलाव में चाहिए, साइट में नहीं।"),
    "Dispersion surtout verticale (σ {a:.1f} mm contre {b:.1f} mm).": ("Spread is mostly vertical (σ {a:.1f} mm vs {b:.1f} mm).", "फैलाव मुख्यतः ऊपर-नीचे है (σ {a:.1f} मिमी बनाम {b:.1f} मिमी)।"),
    "Dispersion surtout horizontale (σ {a:.1f} mm contre {b:.1f} mm).": ("Spread is mostly horizontal (σ {a:.1f} mm vs {b:.1f} mm).", "फैलाव मुख्यतः दाएँ-बाएँ है (σ {a:.1f} मिमी बनाम {b:.1f} मिमी)।"),
    "Première moitié de séance : {a:.2f} points par plomb ; dernière moitié : {b:.2f} ({d:+.2f}).":
        ("First half of the session: {a:.2f} points per shot; last half: {b:.2f} ({d:+.2f}).",
         "सत्र का पहला आधा: {a:.2f} अंक प्रति निशाना; आख़िरी आधा: {b:.2f} ({d:+.2f})।"),
    "{n} impact(s) isolé(s), loin du groupement (lâchers ratés probables).":
        ("{n} flyer(s), far from the group (probably poor releases).", "{n} निशाने ग्रुप से बहुत दूर (शायद ट्रिगर की चूक)।"),
    # compte rendu
    "Compte rendu de tir — {date}": ("Shooting report — {date}", "शूटिंग रिपोर्ट — {date}"),
    "carton de {side:g} mm · calibre {cal:g} mm": ("{side:g} mm card · calibre {cal:g} mm", "{side:g} मिमी कार्ड · कैलिबर {cal:g} मिमी"),
    "{n} carton(s), de {a} à {b} (heures des photos)": ("{n} card(s), from {a} to {b} (photo times)", "{n} कार्ड, {a} से {b} तक (फ़ोटो का समय)"),
    "Séance vide.": ("Empty session.", "खाली सत्र।"),
    "Provisoire : {n} carton(s) non validé(s).": ("Provisional: {n} card(s) not validated.", "अस्थायी: {n} कार्ड की पुष्टि बाकी।"),
    "Carton {n} — {what}.": ("Card {n} — {what}.", "कार्ड {n} — {what}।"),
    "Détection multipasse : {auto} impact(s) automatique(s), confiance moyenne {mean:.0%}, {check} à vérifier ; {manual} sans note (saisie manuelle).":
        ("Multipass detection: {auto} automatic shot(s), mean confidence {mean:.0%}, {check} to check; {manual} added by hand.",
         "मल्टीपास पहचान: {auto} स्वचालित निशाने, औसत विश्वास {mean:.0%}, {check} जाँचने योग्य; {manual} हाथ से जोड़े।"),
    "Certaines heures viennent de la date du fichier, pas de la prise de vue.":
        ("Some times come from the file date, not from the camera.", "कुछ समय फ़ाइल की तारीख़ से हैं, कैमरे से नहीं।"),
    "Aucun impact compté.": ("No shots counted.", "कोई निशाना नहीं गिना गया।"),
    "Résultat": ("Result", "परिणाम"),
    "Total": ("Total", "कुल"),
    "Décimal": ("Decimal", "दशमलव"),
    "Moyenne": ("Average", "औसत"),
    "Mouches": ("Inner tens", "इनर टेन"),
    "Carton": ("Card", "कार्ड"),
    "Équivalent ISSF 10 m": ("ISSF 10 m equivalent", "ISSF 10 मी तुल्य"),
    "Séries (une par carton)": ("Series (one per card)", "सीरीज़ (प्रति कार्ड एक)"),
    "N°": ("No.", "क्रम"),
    "Plombs : valeurs ISSF décimales": ("Shots: ISSF decimal values", "निशाने: ISSF दशमलव मान"),
    "ISSF déc.": ("ISSF dec.", "ISSF दशमलव"),
    "Cumul": ("Running total", "संचयी"),
    "Groupement et dérive": ("Group and offset", "ग्रुप और विचलन"),
    "Croix rouge : point moyen. Cercle bleu : la moitié des plombs (R50). Cercle vert : plus petit cercle contenant tous les plombs. Ellipse violette : plus petite ellipse les contenant tous (angle depuis l’horizontale, vers le haut). Les dimensions incluent le diamètre du plomb.":
        ("Red cross: mean point of impact. Blue circle: half of the shots (R50). Green circle: smallest circle containing every shot. "
         "Purple ellipse: smallest ellipse containing every shot (angle from the horizontal, counter-clockwise). Sizes include the pellet diameter.",
         "लाल क्रॉस: औसत बिंदु। नीला घेरा: आधे निशाने (R50)। हरा वृत्त: सभी निशानों को समेटने वाला सबसे छोटा वृत्त। "
         "बैंगनी दीर्घवृत्त: सभी निशानों को समेटने वाला सबसे छोटा दीर्घवृत्त (कोण क्षैतिज से ऊपर की ओर)। माप में छर्रे का व्यास शामिल है।"),
    "Détail par carton": ("Details for each card", "हर कार्ड का ब्योरा"),
    "Cartons cumulés : {list}": ("Cards included: {list}", "शामिल कार्ड: {list}"),
    "Aucun carton sélectionné.": ("No card selected.", "कोई कार्ड चुना नहीं गया।"),
    "Cercle englobant Ø": ("Enclosing circle Ø", "समाविष्ट वृत्त Ø"),
    "Surface du cercle": ("Circle area", "वृत्त का क्षेत्रफल"),
    "Ellipse D1 × D2": ("Ellipse D1 × D2", "दीर्घवृत्त D1 × D2"),
    "Angle de l'ellipse": ("Ellipse angle", "दीर्घवृत्त का कोण"),
    "Surface de l'ellipse": ("Ellipse area", "दीर्घवृत्त का क्षेत्रफल"),
    "Direction": ("Direction", "दिशा"),
    "Distance au centre": ("Distance from centre", "केंद्र से दूरी"),
    "Cartons du groupement": ("Cards in group", "ग्रुप के कार्ड"),
    "Point moyen X": ("Mean point X", "औसत बिंदु X"),
    "Point moyen Y": ("Mean point Y", "औसत बिंदु Y"),
    "Dérive": ("Offset", "विचलन"),
    "Rayon moyen": ("Mean radius", "औसत त्रिज्या"),
    "Écart extrême": ("Extreme spread", "अधिकतम फैलाव"),
    "{drift:.1f} mm à {clock}": ("{drift:.1f} mm at {clock}", "{drift:.1f} मिमी, {clock} दिशा"),
    "Analyse": ("Analysis", "विश्लेषण"),
    "Répartition des valeurs (carton)": ("Score distribution (card)", "अंकों का वितरण (कार्ड)"),
    "Moyenne par plomb, carton après carton": ("Average per shot, card by card", "प्रति निशाना औसत, कार्ड-दर-कार्ड"),
    "Dérive (mm), carton après carton": ("Offset (mm), card by card", "विचलन (मिमी), कार्ड-दर-कार्ड"),
    " (essai)": (" (sighter)", " (अभ्यास)"),
}
