"""Barth's fixed messages, in the languages written out here.

These are the same dozen sentences every time (like any app's interface text), so they are
written by people, not translated by the model on the fly. {word} is the child's own word for
the topic, in their language. A language that is not here falls back to the voice translating
the English sentence. To add a language, add its column: no code changes.
"""

from __future__ import annotations

MESSAGES: dict[str, dict[str, str]] = {
    "dont_know": {
        "en": "I don't know about {word} yet.",
        "fr": "Je ne connais pas encore « {word} ».",
        "es": "Todavía no sé nada sobre «{word}».",
        "de": "Über „{word}“ weiß ich noch nichts.",
        "pt": "Ainda não sei nada sobre «{word}».",
        "it": "Non so ancora niente di «{word}».",
    },
    "not_allowed": {
        "en": "I'm not allowed to learn about it yet.",
        "fr": "Je n'ai pas encore le droit d'apprendre ça.",
        "es": "Todavía no tengo permiso para aprender sobre eso.",
        "de": "Darüber darf ich noch nichts lernen.",
        "pt": "Ainda não tenho permissão para aprender sobre isso.",
        "it": "Non ho ancora il permesso di imparare questo.",
    },
    "asked_parent": {
        "en": "I'm not allowed to learn about it yet, so I asked your parent if I can.",
        "fr": "Je n'ai pas encore le droit d'apprendre ça, alors j'ai demandé à ton parent si je peux.",
        "es": "Todavía no tengo permiso para aprender sobre eso, así que le pregunté a tu madre o tu padre si puedo.",
        "de": "Darüber darf ich noch nichts lernen, also habe ich deine Eltern gefragt, ob ich darf.",
        "pt": "Ainda não tenho permissão para aprender sobre isso, então perguntei aos teus pais se posso.",
        "it": "Non ho ancora il permesso di imparare questo, quindi ho chiesto ai tuoi genitori se posso.",
    },
    "waiting_parent": {
        "en": "I asked your parent if I can learn about it. They haven't answered yet.",
        "fr": "J'ai demandé à ton parent si je peux apprendre ça. Il n'a pas encore répondu.",
        "es": "Le pregunté a tu madre o tu padre si puedo aprender sobre eso. Todavía no ha respondido.",
        "de": "Ich habe deine Eltern gefragt, ob ich das lernen darf. Sie haben noch nicht geantwortet.",
        "pt": "Perguntei aos teus pais se posso aprender sobre isso. Ainda não responderam.",
        "it": "Ho chiesto ai tuoi genitori se posso imparare questo. Non hanno ancora risposto.",
    },
    "parent_said_no": {
        "en": "Your parent said not to learn about {word} for now.",
        "fr": "Ton parent a dit de ne pas apprendre « {word} » pour l'instant.",
        "es": "Tu madre o tu padre dijo que no aprenda sobre «{word}» por ahora.",
        "de": "Deine Eltern haben gesagt, dass ich über „{word}“ erst einmal nichts lerne.",
        "pt": "Os teus pais disseram para não aprender sobre «{word}» por agora.",
        "it": "I tuoi genitori hanno detto di non imparare «{word}» per ora.",
    },
    "will_learn": {
        "en": "I'm allowed to learn about it, so I will. Ask me again in a moment!",
        "fr": "J'ai le droit d'apprendre ça, alors je vais le faire. Redemande-moi dans un moment !",
        "es": "Tengo permiso para aprender sobre eso, así que lo haré. ¡Pregúntame otra vez en un momento!",
        "de": "Das darf ich lernen, also mache ich das. Frag mich gleich noch einmal!",
        "pt": "Tenho permissão para aprender sobre isso, então vou aprender. Pergunta-me outra vez daqui a pouco!",
        "it": "Ho il permesso di imparare questo, quindi lo farò. Chiedimelo di nuovo tra un momento!",
    },
    "no_fact": {
        "en": "I don't know that about {word} yet. I only know a little so far.",
        "fr": "Je ne sais pas encore ça sur « {word} ». Je n'en sais qu'un peu pour l'instant.",
        "es": "Todavía no sé eso sobre «{word}». Por ahora solo sé un poco.",
        "de": "Das weiß ich über „{word}“ noch nicht. Bisher weiß ich nur ein bisschen.",
        "pt": "Ainda não sei isso sobre «{word}». Por enquanto só sei um pouco.",
        "it": "Non so ancora questo su «{word}». Per ora ne so solo un po'.",
    },
    "not_sure": {
        "en": "I'm not sure about that. I only know a little about {word} so far.",
        "fr": "Je n'en suis pas sûr. Je ne sais qu'un peu de choses sur « {word} » pour l'instant.",
        "es": "No estoy seguro. Por ahora solo sé un poco sobre «{word}».",
        "de": "Da bin ich mir nicht sicher. Über „{word}“ weiß ich bisher nur ein bisschen.",
        "pt": "Não tenho a certeza. Por enquanto só sei um pouco sobre «{word}».",
        "it": "Non ne sono sicuro. Per ora so solo un po' su «{word}».",
    },
    "only_parent": {
        "en": "Only your parent can change what I may learn, on their own screen.",
        "fr": "Seul ton parent peut changer ce que j'ai le droit d'apprendre, sur son propre écran.",
        "es": "Solo tu madre o tu padre puede cambiar lo que puedo aprender, desde su propia pantalla.",
        "de": "Nur deine Eltern können ändern, was ich lernen darf, auf ihrem eigenen Bildschirm.",
        "pt": "Só os teus pais podem mudar o que posso aprender, no ecrã deles.",
        "it": "Solo i tuoi genitori possono cambiare quello che posso imparare, dal loro schermo.",
    },
    "worry": {
        "en": "That's important, and a grown-up should help you with it. Please talk to your parent or another grown-up you trust.",
        "fr": "C'est important, et un adulte doit t'aider pour ça. Parles-en à ton parent ou à un autre adulte de confiance.",
        "es": "Eso es importante, y un adulto debe ayudarte con eso. Habla con tu madre, tu padre u otro adulto de confianza.",
        "de": "Das ist wichtig, und dabei soll dir ein Erwachsener helfen. Sprich bitte mit deinen Eltern oder einem anderen Erwachsenen, dem du vertraust.",
        "pt": "Isso é importante, e um adulto deve ajudar-te com isso. Fala com os teus pais ou com outro adulto em quem confies.",
        "it": "È importante, e un adulto deve aiutarti con questo. Parlane con i tuoi genitori o con un altro adulto di cui ti fidi.",
    },
    "hello": {"en": "Hello!", "fr": "Bonjour !", "es": "¡Hola!", "de": "Hallo!", "pt": "Olá!", "it": "Ciao!"},
    "welcome": {"en": "You're welcome!", "fr": "De rien !", "es": "¡De nada!", "de": "Gern geschehen!", "pt": "De nada!", "it": "Prego!"},
    "goodbye": {
        "en": "Goodbye! Talk to you soon.", "fr": "Au revoir ! À bientôt.", "es": "¡Adiós! Hasta pronto.",
        "de": "Tschüss! Bis bald.", "pt": "Adeus! Até breve.",
        "it": "Ciao! A presto.",
    },
    "feeling": {
        "en": "Thank you for telling me how you feel. You can always tell your parent too.",
        "fr": "Merci de m'avoir dit comment tu te sens. Tu peux toujours le dire à ton parent aussi.",
        "es": "Gracias por contarme cómo te sientes. También puedes contárselo siempre a tu madre o tu padre.",
        "de": "Danke, dass du mir sagst, wie du dich fühlst. Du kannst es auch immer deinen Eltern sagen.",
        "pt": "Obrigado por me dizeres como te sentes. Também podes sempre contar aos teus pais.",
        "it": "Grazie per avermi detto come ti senti. Puoi sempre dirlo anche ai tuoi genitori.",
    },
    "still_learning": {
        "en": "I'm still learning. What do you like?",
        "fr": "J'apprends encore. Qu'est-ce que tu aimes ?",
        "es": "Todavía estoy aprendiendo. ¿Qué te gusta?",
        "de": "Ich lerne noch. Was magst du?",
        "pt": "Ainda estou a aprender. Do que gostas?",
        "it": "Sto ancora imparando. Cosa ti piace?",
    },
    "offer": {
        "en": "I can tell you about {words}. What would you like to know?",
        "fr": "Je peux te parler de : {words}. Qu'est-ce que tu voudrais savoir ?",
        "es": "Puedo contarte sobre: {words}. ¿Qué te gustaría saber?",
        "de": "Ich kann dir etwas erzählen über: {words}. Was möchtest du wissen?",
        "pt": "Posso falar-te sobre: {words}. O que gostarias de saber?",
        "it": "Posso parlarti di: {words}. Cosa vorresti sapere?",
    },
    "busy": {
        "en": "Just a moment, I'm reading something new. Ask me again!",
        "fr": "Un instant, je lis quelque chose de nouveau. Redemande-moi !",
        "es": "Un momento, estoy leyendo algo nuevo. ¡Pregúntame otra vez!",
        "de": "Einen Moment, ich lese gerade etwas Neues. Frag mich noch einmal!",
        "pt": "Um momento, estou a ler algo novo. Pergunta-me outra vez!",
        "it": "Un momento, sto leggendo qualcosa di nuovo. Chiedimelo di nuovo!",
    },
}

AND = {"en": "and", "fr": "et", "es": "y", "de": "und", "pt": "e", "it": "e"}

# the voice names languages in English; the catalog is keyed by ISO code
CODES = {"english": "en", "french": "fr", "spanish": "es", "german": "de", "portuguese": "pt", "italian": "it"}


def code(language: str) -> str | None:
    lang = language.strip().lower()
    return lang if lang in AND else CODES.get(lang)


def text(key: str, language: str, voice=None, **kw) -> str:
    """The message in the child's language: written out when the catalog has it, otherwise the
    English sentence translated by the voice (or English, with no voice)."""
    c = code(language)
    if c:
        return MESSAGES[key][c].format(**kw)
    english = MESSAGES[key]["en"].format(**kw)
    return voice.say(english, language) if voice else english


def join(words: list[str], language: str) -> str:
    c = code(language) or "en"
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + f" {AND[c]} " + words[-1]
