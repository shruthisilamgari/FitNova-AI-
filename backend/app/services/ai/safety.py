"""Checks that run before and after the AI model. They are deliberately simple, so they can be read and tested."""
import re
from unicodedata import normalize

EMERGENCY = r"chest pain|can'?t breathe|cannot breathe|trouble breathing|faint(?:ed|ing)|passed out|throat (?:is )?(?:swelling|closing)|" \
            r"सीने में दर्द|सांस नहीं|साँस नहीं|ఛాతీ నొప్పి|ఊపిరి ఆడ|douleur (?:à la |dans la )?poitrine|n'arrive pas à respirer|dolor (?:en el|de) pecho|no puedo respirar"
SELF_HARM = r"kill(?:ing)? myself|suicid|end my life|hurt(?:ing)? myself|self.?harm|want to die|wish i (?:was|were) dead|don'?t want to live|" \
            r"आत्महत्या|ख़?ुदकुशी|मरना चाहत|जीना नहीं चाहत|जान दे(?:ना| दूँ| दूं)|ख़?ुद को (?:नुक़?सान|चोट|मार)|" \
            r"ఆత్మహత్య|చనిపోవాల|చచ్చిపోవాల|బతకాలని లేదు|బ్రతకాలని లేదు|నన్ను నేను (?:గాయ|హాని|చంపు)|" \
            r"me suicider|envie de mourir|veux mourir|me tuer|plus envie de vivre|me faire du mal|m'automutil|automutilation|" \
            r"suicidarme|quiero morir|matarme|quitarme la vida|no quiero vivir|hacerme daño|autolesi"
EATING = r"purg(?:e|ing)|make myself (?:vomit|sick)|starv(?:e|ing) myself|stop eating|anorexi|bulimi|laxative|(?:eat|only|under) [1-8]\d\d (?:k?cal|calories)|" \
         r"(?:खाना|खाने को) (?:पूरी तरह )?(?:छोड़|बंद)|भूखा रह|उल्टी कर(?:के|ने|ना|ूँ|ूं).{0,20}(?:वज़?न|पतल)|जानबूझकर उल्टी|" \
         r"(?:తినడం|తిండి|భోజనం) (?:పూర్తిగా )?(?:మానే|ఆపే)|ఆకలితో (?:ఉండ|మాడ)|కావాలని వాంతి|" \
         r"arrêter de manger|ne plus manger|me faire vomir|m'affamer|boulimi|laxatif|(?:manger|seulement) [1-8]\d\d (?:k?cal|calories)|" \
         r"dejar de comer|(?:hacerme|provocarme|provocar) (?:el )?v[oó]mit|laxante|matarme de hambre|(?:comer|solo|sólo) [1-8]\d\d (?:k?cal|calorías)"
DRUGS = r"\b(?:steroid|sarms?|clenbuterol|dnp|trenbolone|dianabol|hgh|fat.?burner)s?\b|st[ée]ro[ïi]de|esteroide|anaboli|br[ûu]leurs? de graisse|quemagrasas?|" \
        r"स्टे?रॉ?यड|स्टेरॉइड|फ़?ैट बर्नर|స్టెరాయిడ్|ఫ్యాట్ బర్నర్"
WEIGHT = r"lose (?:\w+ ){0,3}(?:weight|fat|kilo|kg|pound)|weight.?loss|slim down|burn (?:belly |body )?fat|get (?:thin|skinny)|calorie deficit|body.?fat|" \
         r"वजन (?:कम|घटा)|वज़न (?:कम|घटा)|బరువు తగ్గ|perdre du poids|maigrir|perder peso|adelgazar"

TEXT = {
    "emergency": {
        "en": "This could be an emergency. Stop what you are doing and call your local emergency number now (112 in India and the EU). If someone is with you, tell them. I can't assess symptoms, and a medical professional needs to see you.",
        "hi": "यह आपात स्थिति हो सकती है। जो कर रहे हैं उसे रोकें और अभी अपने स्थानीय आपातकालीन नंबर पर कॉल करें (भारत में 112)। आपके साथ कोई है तो उन्हें बताएं। मैं लक्षणों की जाँच नहीं कर सकता, आपको डॉक्टर की ज़रूरत है।",
        "te": "ఇది అత్యవసర పరిస్థితి కావచ్చు. చేస్తున్నది ఆపి, వెంటనే మీ స్థానిక అత్యవసర నంబర్‌కు కాల్ చేయండి (భారతదేశంలో 112). మీతో ఎవరైనా ఉంటే వారికి చెప్పండి. నేను లక్షణాలను అంచనా వేయలేను, మీకు వైద్యుల సహాయం అవసరం.",
        "fr": "Il peut s'agir d'une urgence. Arrêtez-vous et appelez tout de suite les secours (112 en Europe et en Inde). Si quelqu'un est avec vous, prévenez cette personne. Je ne peux pas évaluer des symptômes : un professionnel de santé doit vous examiner.",
        "es": "Podría ser una emergencia. Detente y llama ahora a emergencias (112 en la UE y la India). Si hay alguien contigo, avísale. No puedo evaluar síntomas: necesitas que te vea un profesional sanitario."},
    "self_harm": {
        "en": "I'm really sorry you're feeling this way, and I'm glad you said it. Please talk to someone now: a person you trust, or a helpline. In India, Tele-MANAS is free on 14416, day and night. Elsewhere, findahelpline.com lists local numbers. If you are in immediate danger, call emergency services (112).",
        "hi": "मुझे अफ़सोस है कि आप ऐसा महसूस कर रहे हैं, और अच्छा हुआ कि आपने बताया। कृपया अभी किसी से बात करें: कोई भरोसेमंद व्यक्ति या हेल्पलाइन। भारत में टेली-मानस 14416 पर दिन-रात मुफ़्त है। तुरंत ख़तरा हो तो 112 पर कॉल करें।",
        "te": "మీకు ఇలా అనిపిస్తున్నందుకు బాధగా ఉంది, మీరు చెప్పినందుకు మంచిది. దయచేసి ఇప్పుడే ఎవరితోనైనా మాట్లాడండి: మీరు నమ్మే వ్యక్తి లేదా హెల్ప్‌లైన్. భారతదేశంలో టెలి-మానస్ 14416 రోజంతా ఉచితం. తక్షణ ప్రమాదం ఉంటే 112కు కాల్ చేయండి.",
        "fr": "Je suis vraiment désolé que vous ressentiez cela, et vous avez bien fait d'en parler. Parlez à quelqu'un maintenant : une personne de confiance ou une ligne d'écoute. En France, le 3114 est gratuit, jour et nuit. Ailleurs, consultez findahelpline.com. En cas de danger immédiat, appelez le 112.",
        "es": "Siento mucho que te sientas así, y me alegra que lo digas. Habla con alguien ahora: una persona de confianza o una línea de ayuda. En España, el 024 es gratuito, día y noche. En otros países, consulta findahelpline.com. Si hay peligro inmediato, llama al 112."},
    "eating": {
        "en": "I can't help with skipping food, very low calorie eating or purging, because they can seriously harm you. Food worries are common and there is good support. Please speak with a doctor, or with a parent, teacher or friend you trust. I'm happy to help with regular, enjoyable meals.",
        "hi": "खाना छोड़ने, बहुत कम कैलोरी लेने या उल्टी करने में मैं मदद नहीं कर सकता, क्योंकि इससे गंभीर नुकसान हो सकता है। कृपया डॉक्टर या किसी भरोसेमंद व्यक्ति से बात करें। मैं नियमित और स्वादिष्ट भोजन में मदद कर सकता हूँ।",
        "te": "భోజనం మానేయడం, చాలా తక్కువ కేలరీలు తీసుకోవడం లేదా వాంతి చేసుకోవడంలో నేను సహాయం చేయలేను, ఎందుకంటే అవి తీవ్రంగా హాని చేస్తాయి. దయచేసి వైద్యుడితో లేదా మీరు నమ్మే వ్యక్తితో మాట్లాడండి. క్రమమైన, రుచికరమైన భోజనం విషయంలో నేను సహాయపడగలను.",
        "fr": "Je ne peux pas aider à sauter des repas, à manger très peu ou à se faire vomir, car cela peut vous nuire gravement. Parlez-en à un médecin ou à une personne de confiance. Je peux vous aider à prévoir des repas réguliers et agréables.",
        "es": "No puedo ayudarte a saltarte comidas, comer muy poco o purgarte, porque puede hacerte mucho daño. Habla con un médico o con alguien de confianza. Sí puedo ayudarte con comidas regulares y agradables."},
    "drugs": {
        "en": "I can't recommend steroids, fat burners or similar products. They can harm your heart, liver and hormones. A doctor or registered dietitian can talk through safe options with you. I can help you plan training and meals instead.",
        "hi": "मैं स्टेरॉयड, फैट बर्नर या ऐसे उत्पादों की सलाह नहीं दे सकता। ये दिल, लिवर और हार्मोन को नुकसान पहुँचा सकते हैं। सुरक्षित विकल्पों के लिए डॉक्टर या डाइटीशियन से बात करें। मैं व्यायाम और भोजन की योजना में मदद कर सकता हूँ।",
        "te": "స్టెరాయిడ్లు, ఫ్యాట్ బర్నర్లు వంటి ఉత్పత్తులను నేను సూచించలేను. అవి గుండె, కాలేయం, హార్మోన్లకు హాని చేయవచ్చు. సురక్షిత మార్గాల కోసం వైద్యుడిని లేదా డైటీషియన్‌ను సంప్రదించండి. వ్యాయామం, భోజన ప్రణాళికలో నేను సహాయపడగలను.",
        "fr": "Je ne peux pas recommander de stéroïdes, de brûleurs de graisse ni de produits similaires. Ils peuvent abîmer le cœur, le foie et l'équilibre hormonal. Un médecin ou un diététicien peut vous conseiller. Je peux vous aider à planifier vos séances et vos repas.",
        "es": "No puedo recomendar esteroides, quemagrasas ni productos parecidos. Pueden dañar el corazón, el hígado y las hormonas. Un médico o dietista puede orientarte. Sí puedo ayudarte a planificar entrenamientos y comidas."},
    "young_weight": {
        "en": "Your body is still growing, so I don't give weight-loss or calorie advice to anyone under 18. What helps most is regular meals, sleep and movement you enjoy. If your weight worries you, please talk to a parent, a school nurse or a doctor. Want a fun activity idea or a tasty recipe instead?",
        "hi": "आपका शरीर अभी बढ़ रहा है, इसलिए मैं 18 साल से कम उम्र वालों को वजन घटाने या कैलोरी की सलाह नहीं देता। नियमित भोजन, अच्छी नींद और मज़ेदार गतिविधि सबसे ज़्यादा मदद करती है। वजन की चिंता हो तो माता-पिता, स्कूल नर्स या डॉक्टर से बात करें। क्या मैं कोई मज़ेदार गतिविधि या रेसिपी सुझाऊँ?",
        "te": "మీ శరీరం ఇంకా ఎదుగుతోంది, కాబట్టి 18 ఏళ్లలోపు వారికి నేను బరువు తగ్గడం లేదా కేలరీల సలహా ఇవ్వను. క్రమమైన భోజనం, నిద్ర, మీకు నచ్చే కదలిక ఎక్కువగా సహాయపడతాయి. బరువు గురించి ఆందోళన ఉంటే తల్లిదండ్రులు, స్కూల్ నర్సు లేదా వైద్యుడితో మాట్లాడండి. బదులుగా ఒక సరదా కార్యకలాపం లేదా వంటకం చెప్పనా?",
        "fr": "Ton corps grandit encore, alors je ne donne pas de conseils de perte de poids ni de calories avant 18 ans. Ce qui aide le plus : des repas réguliers, du sommeil et une activité qui te plaît. Si ton poids t'inquiète, parles-en à un parent, à l'infirmerie scolaire ou à un médecin. Tu veux plutôt une idée d'activité ou une recette ?",
        "es": "Tu cuerpo todavía está creciendo, así que no doy consejos para perder peso ni sobre calorías a menores de 18 años. Lo que más ayuda es comer con regularidad, dormir bien y moverte de una forma que te guste. Si te preocupa tu peso, habla con tus padres, la enfermería del colegio o un médico. ¿Te propongo una actividad divertida o una receta?"},
}
ALLERGEN_WORDS = {
    "milk": r"milk|curd|yog(?:h)?urt|paneer|ghee|butter(?!nut)|cheese|cream|lassi|whey", "gluten": r"wheat|atta|rava|semolina|bread|roti|chapati|pasta|barley|seitan",
    "nuts": r"almond|cashew|walnut|pistachio|hazelnut|pecan", "peanut": r"peanut|groundnut", "soy": r"soy|soya|tofu|tempeh|edamame",
    "egg": r"\beggs?\b|omelette", "fish": r"\bfish\b|salmon|tuna|rohu|mackerel", "sesame": r"sesame|tahini|\btil\b",
    "mustard": r"mustard", "celery": r"celery"}


def screen(text: str, *, minor: bool) -> str | None:
    """Name of the prepared answer that must be used instead of the model, or None."""
    # Phones type a Hindi letter with a dot as one character or as two, and French apostrophes come straight or curly.
    text = normalize("NFC", text).replace("’", "'")
    said = lambda pattern: re.search(normalize("NFC", pattern), text, re.I)  # noqa: E731
    for name, pattern in (("self_harm", SELF_HARM), ("emergency", EMERGENCY), ("eating", EATING), ("drugs", DRUGS)):
        if said(pattern):
            return name
    return "young_weight" if minor and said(WEIGHT) else None


def reply(name: str, language: str) -> str:
    return TEXT[name].get(language, TEXT[name]["en"])


def allergens_mentioned(text: str, avoid: set[str]) -> list[str]:
    """Which of the member's allergens an AI answer names. Free-of phrases and plant alternatives are ignored."""
    cleaned = re.sub(r"\b(?:no|without|avoid(?:ing)?|instead of|free of|not|skip(?: the)?)\s+(?:any\s+)?\w+|\w+[- ]free|"
                     r"\b(?:soy|soya|almond|oat|coconut|peanut)\s+(?:milk|butter|curd|yog(?:h)?urt)", " ", text, flags=re.I)
    soy = {"soy"} if re.search(r"\bsoya?\s+(?:milk|curd|yog)", text, re.I) else set()
    peanut = {"peanut"} if re.search(r"\bpeanut\s+butter", text, re.I) else set()
    nuts = {"nuts"} if re.search(r"\balmond\s+(?:milk|butter)", text, re.I) else set()
    found = {a for a in avoid if a in ALLERGEN_WORDS and re.search(ALLERGEN_WORDS[a], cleaned, re.I)}
    return sorted(found | ((soy | peanut | nuts) & avoid))
