"""Local customer help. Rules are ordered from urgent and specific to general."""

import re

# The browser uses these same labels and groups in the order help picker.
TOPICS = {
    "wrong": ("Your meal", "Wrong dish or order"),
    "items": ("Your meal", "Missing items"),
    "quantity": ("Your meal", "Quantity or portion size"),
    "instructions": ("Your meal", "Instructions ignored"),
    "quality": ("Your meal", "Food quality"),
    "packaging": ("Your meal", "Spillage or packaging"),
    "diet": ("Food safety", "Allergy or dietary mix-up"),
    "safety": ("Food safety", "Contamination or illness"),
    "delivery": ("Delivery", "Late or undelivered order"),
    "address": ("Delivery", "Address or wrong drop-off"),
    "courier": ("Delivery", "Delivery partner issue"),
    "change": ("Order and billing", "Change or cancel an order"),
    "payment": ("Order and billing", "Payment or extra charges"),
    "refund": ("Order and billing", "Refund or replacement"),
    "receipt": ("Order and billing", "View bill or receipt"),
    "promo": ("Order and billing", "Coupon or discount"),
    "app": ("More help", "Account or app issue"),
    "other": ("More help", "Something else"),
}

# Advice must be useful even before an order has been selected.
GUIDANCE = {
    "wrong": (
        "I’m sorry you received a different dish.",
        "Maaf kijiye, galat dish mili. Jo mila use order ki list se milayein.",
    ),
    "items": (
        "I’m sorry something was missing. Check the order list for the missing item.",
        "Maaf kijiye, kuch samaan nahi mila. Order list se milayein.",
    ),
    "quantity": (
        "Sorry about the quantity. Check the listed sizes and counts against what arrived.",
        "Maaf kijiye. Order ki quantity aur size se milayein.",
    ),
    "instructions": (
        "Sorry your instructions were missed. This simulator can’t send kitchen notes or change a prepared meal.",
        "Maaf kijiye. Simulator kitchen ko instructions nahi bhej sakta.",
    ),
    "packaging": (
        "I’m sorry the packaging arrived damaged. Keep the packaging details for your report.",
        "Packing ki dikkat ke liye maaf kijiye. Report ke liye packing ki details rakhein.",
    ),
    "quality": (
        "I’m sorry the food wasn’t good.",
        "Maaf kijiye, khana accha nahi tha.",
    ),
    "diet": (
        "Please don’t eat the disputed item. Menu labels can’t verify what arrived. If you suspect a severe allergic reaction, call 112 in India now.",
        "Is dish ko na khaayein. Menu se delivery ki pushti nahi hoti. Gambhir allergy ka shak ho to Bharat mein abhi 112 call karein.",
    ),
    "safety": (
        "Stop eating the affected food. If you feel ill, seek medical help. For an emergency in India, call 112 now.",
        "Yeh khana na khaayein. Tabiyat kharab hai to doctor se madad lein. Bharat mein emergency ke liye abhi 112 call karein.",
    ),
    "delivery": ("Sorry you’re still waiting.", "Intezaar ke liye maaf kijiye."),
    "address": (
        "A placed order can’t be redirected here. Edit your profile for future deliveries.",
        "Placed order ka address nahi badal sakte. Agli delivery ke liye profile badlein.",
    ),
    "courier": (
        "Sorry about the delivery experience. This simulation has no live rider or calling service.",
        "Delivery mein dikkat ke liye maaf kijiye. Simulator mein asli rider ya calling service nahi hai.",
    ),
    "change": (
        "Placed orders can’t be edited. Cancellation is possible only before dispatch. Check My orders before ordering again.",
        "Placed order edit nahi hota. Dispatch se pehle hi cancel kar sakte hain. My orders dekhein.",
    ),
    "payment": (
        "Twiggy Genie doesn’t collect payments. For a real debit, check your payment app and contact your bank through its official channel. Don’t share payment details here.",
        "Yahan payment nahi li jaati. Asli debit ke liye payment app aur bank se check karein. Payment details share na karein.",
    ),
    "refund": (
        "This simulator can’t send money or dispatch a replacement. You can check the order and record a local request.",
        "Simulator refund ya replacement nahi bhej sakta. Aap local request save kar sakte hain.",
    ),
    "receipt": (
        "I can show the simulated order breakdown. This is not a tax invoice.",
        "Simulated order ka hisaab dekh sakte hain. Yeh tax invoice nahi hai.",
    ),
    "promo": (
        "This simulator uses menu prices. Coupons and cashback aren’t supported.",
        "Yahan menu ka price lagta hai. Coupon ya cashback uplabdh nahi hai.",
    ),
    "app": (
        "Check the account in Settings and review My orders before retrying checkout. Never share a password or verification code here.",
        "Settings mein account aur My orders check karein. Password ya OTP yahan share na karein.",
    ),
    "other": (
        "Sorry something went wrong. You can describe it in a private local report.",
        "Maaf kijiye. Dikkat ki details local report mein likh sakte hain.",
    ),
    "help": (
        "I can help you check an order and record a local issue. There’s no live support team in this simulator.",
        "Order check kar sakta hoon aur local report save kar sakta hoon. Yahan live support team nahi hai.",
    ),
    "urgent": (
        "If this is happening now, call 112 in India immediately or your local emergency number. Don’t wait for chat. Genie cannot call for you.",
        "Agar abhi aisa ho raha hai to Bharat mein turant 112 ya apne local emergency number par call karein. Chat ka intezaar na karein. Genie call nahi kar sakta.",
    ),
}


def clean(text):
    t = text.casefold().replace("’", "").replace("'", "").replace("reciev", "receiv")
    return re.sub(r"\s+", " ", t.replace("-", " ")).strip(" .!?")


# Identify evidence of a past delivery. A prospective swap such as "can I get X
# instead of Y" belongs to the meal planner, even when both dishes are named.
RECEIVED = r"\b(?:got|received|delivered|sent|brought|gave me|served|arrived|was given|mila|bheja|aaya)\b"
SWAP = r"\b(?:instead of|in place of|rather than|ki jagah|ke badle|ki jaga)\b"

# Rules within a category are alternatives. Requiring an incident cue avoids
# routing a new request for a particular meal to an existing order.
RULES = {
    "urgent": (
        r"cant breathe",
        r"cannot breathe",
        r"trouble breathing",
        r"difficulty breathing",
        r"struggling to breathe",
        r"throat (?:is )?(?:closing|swelling|tight)",
        r"swollen (?:tongue|throat|lips)",
        r"(?:tongue|lips) (?:are |is )?swelling",
        r"anaphyla\w+",
        r"choking",
        r"in immediate danger",
        r"threatening me",
        r"saans nahi aa",
    ),
    "safety": (
        r"food poisoning",
        r"(?:sick|ill|vomiting|nauseous|unwell|diarrh\w+|stomach ache|stomach pain) after",
        r"(?:made me|got|fell|feeling) (?:sick|ill)",
        r"contaminat\w*",
        r"tamper\w*",
        r"(?:hair|insect|bug|cockroach|ant|worm|stone|plastic|glass|metal|mould|mold|foreign object|fly) (?:was |is )?(?:inside|in|on) (?:my |the |this )?\w+",
        r"(?:found|saw|contains?) (?:a |an |some )?(?:hair|worm|bug|cockroach|ant|insect|stone|glass|plastic|mould|mold)",
        r"seal (?:was |is )?(?:open|broken|missing)",
        r"broken seal",
        r"expired food",
        r"khane mein baal",
        r"खाने में बाल",
    ),
    "diet": (
        r"allergic reaction",
        r"allergy (?:issue|mix up)",
        r"dietary (?:violation|mix up)",
        r"(?:ordered|asked for|wanted) (?:pure )?(?:veg(?:etarian)?|jain|vegan|eggless).{0,60}(?:non ?veg|meat|fish|egg|chicken|mutton|onion|garlic)",
        r"(?:veg|jain) ki jagah (?:non ?veg|chicken|mutton|meat|egg)",
        r"(?:found|sent|got|received) (?:a |some )?(?:meat|egg|chicken|fish|mutton) in (?:my |the )?(?:veg|vegetarian|jain|vegan)",
        r"(?:meat|non ?veg|chicken|mutton|egg|prawns?|fish) in (?:my |the )?(?:veg|vegetarian|vegan|jain)",
        r"(?:got|received|was sent|delivered|sent) .{0,30}(?:chicken|mutton|fish|meat|non ?veg|egg).{0,30}instead of (?:my )?(?:veg|vegetarian|vegan|jain)",
        r"(?:allergic to|allergy to) .{1,30}(?:but|yet) .{0,25}(?:received|got|added|included)",
        r"(?:vegetarian|vegan|jain|veg) (?:and |but )?(?:i )?(?:got|received|was sent) (?:non ?veg|chicken|mutton|meat|fish|egg)",
    ),
    "packaging": (
        r"spill(?:ed|t|age|ing)?",
        r"leak(?:s|ed|ing|age)?",
        r"(?:damaged|torn|open|crushed|broken|wet|bad|poor|dirty|smashed|loose) (?:box|bag|package|packaging|packing|container|lid|parcel)",
        r"(?:box|lid|bag|package|packaging|container|parcel|packing) (?:was |is |came |arrived )?(?:bad|damaged|torn|open|crushed|broken|wet|poor|dirty|smashed|loose)",
        r"gir gaya",
        r"packet phata",
        r"खाना गिर गया",
    ),
    "address": (
        r"wrong (?:delivery )?(?:address|house|building|location|door|flat|place|person)",
        r"(?:change|update|edit|correct) (?:my |the )?(?:delivery )?(?:address|location)",
        r"delivered (?:somewhere else|to someone else|to my neighbou?r)",
        r"address (?:is |was )?(?:wrong|incorrect|galat)",
        r"galat (?:pata|address|jagah)",
        r"delivered (?:at|to) (?:a |the )?different (?:place|location|address|house)",
        r"left (?:it )?at (?:the )?wrong door",
    ),
    "courier": (
        r"(?:driver|rider|delivery (?:boy|guy|agent|partner|person|executive)|courier|delivery wala).{0,45}(?:rude|abuse\w*|harass\w*|misbehav\w*|threat\w*|not (?:answering|moving|picking|responding|reachable)|unreachable|asked|demand\w*|extra|call|stuck|refus\w*|unsafe|phone|number|badtameezi)",
        r"(?:rude|contact|call|speak to|talk to|reach) (?:my |the )?(?:delivery (?:boy|partner|guy|agent|person)|driver|rider|courier)",
        r"(?:asked|asking|demanded) (?:me )?for (?:extra money|otp|a tip)",
        r"(?:rider|driver|delivery partner) (?:is |was )?(?:unprofessional|late|missing|lost|not responding)",
    ),
    "payment": (
        r"(?:double|duplicate|extra|wrong|unauthori[sz]ed) (?:debit|charge[ds]?|payment|transaction)",
        r"charged (?:me )?(?:twice|double|extra|more|again|incorrectly)",
        r"overcharged",
        r"(?:money|amount|payment|upi|card|balance|account|paise|paisa) (?:was |has been |got |is )?(?:failed|deducted|debited|charged|pending|stuck|declined|kat|cut|problem|issue)",
        r"(?:paid|debited|deducted) twice",
        r"payment (?:didnt go through|error|not received)",
        r"(?:havent|didnt|not) (?:get|receive) (?:my )?change",
        r"bill (?:is |was )?(?:wrong|incorrect)",
        r"पैसे कट",
        r"(?:failed|pending|duplicate) (?:upi )?payment",
        r"i (?:paid|was charged) but",
        r"amount (?:is )?wrong",
    ),
    "promo": (
        r"coupon",
        r"promo code",
        r"promocode",
        r"cashback",
        r"discount (?:code|missing|not applied|didnt work)",
    ),
    "receipt": (
        r"receipt",
        r"invoice",
        r"(?:my|the|order|itemi[sz]ed|download|show) bill",
        r"price breakdown",
        r"bill breakdown",
    ),
    "change": (
        r"cancel (?:this|that) order",
        r"(?:cant|cannot|unable to) cancel (?:my )?order",
        r"accidentally (?:placed|ordered)",
        r"ordered (?:twice|by mistake|the wrong)",
        r"duplicate order",
        r"order (?:placed|ho gaya) (?:twice|by mistake)",
        r"(?:change|edit|modify) (?:my |the )?(?:placed |confirmed )?order",
        r"(?:cant|unable to|how (?:can|do) i) cancel",
        r"(?:why|who).{0,35}cancel\w*",
        r"order (?:was |got |is )?cancelled",
        r"galti se order",
    ),
    "instructions": (
        r"(?:ignored|missed|didnt follow|did not follow|forgot) (?:my |the )?(?:special |cooking |delivery )?(?:instructions?|request|note)",
        r"instructions? (?:were |was )?(?:ignored|not followed)",
        r"(?:asked|requested|told).{0,32}(?:without|no |less |extra |mild).{0,35}(?:but|still|yet|got|sent|received|added|came)",
    ),
    "quantity": (
        r"(?:sent|got|received) (?:a )?(?:small|medium|large) instead of (?:a )?(?:small|medium|large)",
        r"(?:wrong|less|small|tiny|half|incorrect|insufficient|very little|low) (?:quantity|portion|size)",
        r"(?:portion|quantity|size) (?:is |was )?(?:too |very )?(?:small|less|wrong|tiny|insufficient|little)",
        r"(?:only (?:got|received)|(?:got|received|sent) only) (?:one|two|three|half|\d+)",
        r"(?:ordered|paid for) (?:\d+|two|three|four).{0,45}(?:got|received|delivered|sent) (?:only )?(?:one|two|three|\d+)",
        r"quantity kam",
        r"kam mila",
        r"sirf (?:ek|1) (?:aaya|mila)",
    ),
    "wrong": (
        r"wrong (?:items?|dish|order|product|meal|food|drink|side|pizza|flavou?r|topping|sandwich|biryani|burger|delivery)",
        r"(?:isnt|wasnt|not) what i ordered",
        r"(?:somebody|someone) elses (?:order|food)",
        r"order (?:got |was )?mixed up",
        r"order mix up",
        r"mixed up (?:my |the )?order",
        r"(?:galat|alag) (?:order|item|khana|dish|samaan)",
        r"गलत (?:खाना|ऑर्डर|सामान)",
        r"की जगह.{1,50}(?:मिला|भेजा|आया)",
        r"(?:swapped|mixed up) orders",
        r"this is not my order",
        r"not my food",
        r"kuch aur (?:aaya|mila)",
        r"(?:alag|galat) bheja",
    ),
    "items": (
        r"(?:missing|forgot|forgotten|left out|didnt include|did not send|didnt send|not included) (?:an? |the |my )?(?:items?|dish|product|meal|drink|side|sauce|cutlery|spoon|chutney|raita|fries|dessert|coke|coffee|napkins?)",
        r"(?:one |some |an? )?(?:items?|dish|drink|side|something|part of my order) (?:are |is |was |were )?missing",
        r"incomplete order",
        r"order (?:is |was )?incomplete",
        r"(?:items?|raita|chutney|drink|fries|sambar|sambhar|coke|cutlery) (?:wasnt included|nahi (?:aaya|mila)|nhi mila|not sent)",
        r"आइटम गायब",
        r"(?:forgot|didnt include|left out|didnt send) (?:to (?:send|add|pack) )?(?:my |the )?\w+",
        r"(?:arrived|came|delivered) without (?:the |my )?\w+",
    ),
    "delivery": (
        r"(?:order|restaurant) .{0,20}(?:not accepted|hasnt been accepted|hasnt accepted|still preparing|stuck)",
        r"\d+ (?:minutes?|mins?|hours?) late",
        r"(?:order|food|delivery|meal|package) (?:is |was |running |so |very |too |still )*(?:late|delayed|missing|overdue|not here|not received|yet to arrive|hasnt arrived)",
        r"(?:missing|delayed|late) (?:order|delivery)",
        r"(?:hasnt|havent|didnt|not|never|isnt|wasnt|wont) (?:been |yet |still )?(?:arrive[ds]?|come|came|reach(?:ed)?|deliver(?:ed)?|here|shown up)",
        r"no (?:food|delivery) yet",
        r"still waiting",
        r"taking (?:too long|forever)",
        r"undelivered",
        r"marked (?:as )?delivered",
        r"(?:khana|order|delivery) (?:abhi tak )?(?:nahi|nhi|nahin) (?:aaya|aya|aayi|mila|pahuncha)",
        r"नहीं (?:आया|मिला|पहुंचा)",
        r"(?:order|food) (?:abhi tak )?late hai",
        r"delivery (?:is )?taking too long",
    ),
    "quality": (
        r"(?:was|is|tastes?|tasted|smells?|smelled|arrived|came|seems?|served) (?:very |really |so |too |absolutely |ice )*(?:bad|awful|terrible|horrible|poor|disgusting|stale|spoiled|spoilt|rotten|cold(?! (?:coffee|drink|brew|dessert))|burnt|undercooked|raw|inedible|soggy|uncooked|bland|salty|oily|tasteless|not good)",
        r"(?<!not )(?:bad|poor|terrible|awful|spoiled|stale|rotten|horrible|undercooked|burnt) (?:food|quality|taste|meal)",
        r"food (?:wasnt|isnt) good",
        r"(?:khana|food) (?:kharab|bekar|accha nahi|acha nahi|thanda)",
        r"खाना (?:खराब|अच्छा नहीं|ठंडा)",
        r"(?:was|arrived|came|tasted) (?:way )?(?:too |very )?spicy",
        r"(?:food|dish|meal) is (?:way )?too spicy",
    ),
}

PATTERNS = {
    k: re.compile(r"\b(?:" + "|".join(options) + r")\b") for k, options in RULES.items()
}


def classify(text):
    t = clean(text)
    if PATTERNS["urgent"].search(t):
        return "urgent"
    if PATTERNS["safety"].search(t):
        return "safety"
    if re.search(
        r"\b(?:change|update) (?:the |my )?(?:phone|mobile|contact) number\b|(?:didnt get|no|missing|not received) (?:any |an? |my )?(?:order )?confirmation\b",
        t,
    ):
        return "app"
    if re.search(
        r"\b(?:cant log in|unable to sign in|forgot (?:my )?password|otp (?:issue|not received)|app (?:crashed|crashes|froze|is stuck|isnt working|not working)|checkout (?:failed|stuck)|cart (?:is stuck|wont update)|login (?:failed|issue)|technical issue)\b",
        t,
    ):
        return "app"
    if re.search(
        r"\b(?:allerg\w*|peanuts?|nuts?|dairy|gluten|eggs?|milk|shellfish)\b", t
    ) and re.search(
        r"\b(?:despite|found|contained|came with|had|was in|were in|reaction|was added|added to|sent me)\b",
        t,
    ):
        return "diet"
    for topic in (
        "diet",
        "packaging",
        "address",
        "courier",
        "payment",
        "promo",
        "receipt",
        "change",
        "instructions",
        "quantity",
        "wrong",
    ):
        if PATTERNS[topic].search(t):
            return topic
    incident = re.search(RECEIVED, t)
    if incident and (
        re.search(SWAP, t)
        or re.search(
            r"\b(?:ordered|asked for|expected|wanted)\b.{1,80}\b(?:got|received|delivered|sent|gave me|brought)\b",
            t,
        )
        or re.search(
            r"\b(?:received|got|sent|delivered) (?:a |the )?(?:different|wrong)\b", t
        )
        or re.search(
            r"\b(?:got|received|sent|delivered) .{1,55} (?:but i ordered|not |when i ordered)",
            t,
        )
    ):
        return "wrong"
    if PATTERNS["items"].search(t):
        return "items"
    if re.search(
        r"\b(?:refund\w*|reimburse\w*|replacement|redeliver\w*|return (?:this|my|the) (?:food|order|meal)|money back|paisa wapas|paise wapas|रिफंड)\b",
        t,
    ):
        return "refund"
    if re.search(
        r"\b(?:didnt|havent|never|not|yet to) (?:yet )?(?:received?|get|got|gotten)\b",
        t,
    ):
        whole = re.search(
            r"\b(?:received?|get|got|gotten) (?:(?:the|my|our|any|this|entire) )*(?:food|meal|order|package|it|anything|delivery|parcel|khana)\b",
            t,
        )
        return (
            "delivery"
            if whole or t.endswith(("received", "receive", "got", "get"))
            else "items"
        )
    if PATTERNS["delivery"].search(t):
        return "delivery"
    if re.search(r"\bmissing\b", t):
        return "items"
    if PATTERNS["quality"].search(t):
        return "quality"
    if re.search(
        r"\b(?:not happy|disappointed|unsatisfied|dissatisfied|unhappy|worst experience|terrible service|something (?:is |went )?wrong|(?:help|issue|problem|trouble) with (?:this|that|my|the|an) (?:meal|food|order|delivery)|raise a ticket|order issue|support agent|talk to support)\b",
        t,
    ):
        return "help"
    if re.search(
        r"\b(?:complain\w*|order help|customer (?:service|support|care)|problem with (?:my|the) order|report (?:an? )?(?:problem|issue)|live agent|speak to (?:a )?human|talk to (?:a )?person|support ticket|help with (?:my|the) order|shikayat|शिकायत)\b",
        t,
    ) or t in ("help", "support", "get help", "i need help", "something went wrong"):
        return "help"
    if (
        incident
        and not re.search(
            r"\b(?:can i get|what have you got|have you got|you got|ive got|i have got|can i have|order me|show me|find me)\b",
            t,
        )
        and re.search(
            r"\b(?:i got|i received|they sent|my order came|they delivered|you sent|my food arrived|i was served)\b",
            t,
        )
    ):
        return "help"
    return None
