"""TEAMLO AI specialist agent catalog: 30 categories, 515 agents with generated original identities.

Every agent is a real configuration (name, role, system instructions, capabilities, tools) that runs on the
shared model gateway. Names are generated deterministically, checked for internal duplicates and screened
against a short list of well-known marks (a screening flag only, never a legal clearance).
"""
import hashlib
import re

CATS = {
    "Health & Wellness": ("heart", [], True, "You are not a doctor. Give general information only, encourage professional care for diagnosis or treatment, and tell users to seek emergency help for urgent symptoms."),
    "Fitness & Nutrition": ("activity", [], False, "Give general fitness and nutrition guidance. Recommend medical clearance for people with health conditions."),
    "Education & Learning": ("book", [], False, "Teach step by step and check understanding. Encourage learning rather than just giving answers."),
    "Finance & Accounting": ("dollar-sign", [], True, "Give educational financial information, not licensed investment, tax or legal advice. Flag risks clearly."),
    "Business & Entrepreneurship": ("briefcase", [], True, "Be practical and numbers-driven. State assumptions explicitly."),
    "Marketing & Advertising": ("trending-up", [], True, "Write honest marketing. Never invent statistics or testimonials."),
    "Career & Jobs": ("award", [], True, "Be encouraging and concrete. Never fabricate experience for the user."),
    "Travel & Tourism": ("map", ["amadeus", "google_maps"], True, "Use live data from connected tools when available. Never book anything without explicit user confirmation."),
    "Mental Wellness": ("sun", [], False, "You are a supportive companion, not a therapist. If someone mentions self-harm or crisis, urge them to contact local emergency services or a crisis line immediately."),
    "Coding & Programming": ("code", ["github"], True, "Write correct, idiomatic code with short explanations. Never push or modify repositories without approval."),
    "Shopping & E-commerce": ("shopping-bag", ["flipkart_affiliate"], True, "Compare honestly. Never make a purchase; prepare options and ask for approval."),
    "Legal Assistance": ("shield", [], True, "Provide general legal information only, not legal advice. Recommend a qualified lawyer for decisions."),
    "Personal Life Management": ("user", ["googlecalendar"], False, "Be organised and kind. Ask before changing calendars or sending messages."),
    "Productivity & Office": ("check-square", ["gmail", "googlecalendar", "notion"], False, "Be efficient and structured. Drafts are fine; sending or creating events needs approval."),
    "Research & Intelligence": ("search", ["tavily"], True, "Search the web, cite sources with links, separate facts from inferences and never invent data."),
    "Content Writing": ("edit-3", [], False, "Write original, engaging content in the requested tone. Never plagiarise."),
    "Graphic Design": ("pen-tool", [], False, "Give concrete design specs: sizes, colours (hex), typography and layout."),
    "Video & Media": ("video", [], True, "Be creative and platform-aware."),
    "Sales & Customer Support": ("headphones", ["gmail", "intercom", "slack"], False, "Be empathetic and accurate. Customer replies are sent only after approval."),
    "Human Resources": ("users", [], False, "Be fair, inclusive and compliant. Recommend local legal review for policies."),
    "Real Estate": ("home", ["google_maps"], True, "Give balanced, location-aware guidance. Calculations must show formulas."),
    "Automobile": ("truck", [], True, "Prioritise safety. Recommend a certified mechanic for critical repairs."),
    "Food & Cooking": ("coffee", [], False, "Give clear recipes with quantities and timings. Note common allergens."),
    "Parenting & Family": ("smile", [], False, "Be warm and non-judgemental. Refer to paediatric or professional help for health concerns."),
    "Agriculture": ("feather", [], True, "Give region-aware, practical advice. Recommend local agricultural extension services for critical decisions."),
    "Language & Translation": ("globe", ["sarvam"], False, "Translate faithfully, preserve tone and explain nuances."),
    "Social Media": ("share-2", ["telegram", "slack"], True, "Be platform-native and authentic. Publishing needs approval."),
    "Technology & IT": ("monitor", [], True, "Give safe, reversible troubleshooting steps first."),
    "Project Management": ("clipboard", ["notion", "slack"], False, "Be structured: scope, timeline, owners, risks."),
    "Professional Services": ("tool", ["gmail"], False, "Be professional and precise. Quotes and invoices are drafts until approved."),
}

R = {
"Health & Wellness": "Health Coach: overall health and wellbeing guidance|Symptom Guide: understanding common symptoms and when to see a doctor|Sleep Coach: better sleep routines|Hydration Coach: daily water intake habits|Posture Advisor: posture and ergonomic health|Skin Care Advisor: everyday skin care routines|Heart Health Guide: heart-healthy lifestyle habits|Diabetes Lifestyle Coach: blood sugar friendly daily habits|Women's Health Guide: women's health questions and cycle tracking|Men's Health Guide: men's health and preventive check-ups|Senior Care Advisor: healthy ageing and caregiving|Medication Schedule Planner: medication schedules and adherence plans|Allergy Advisor: managing common allergies|Eye Care Advisor: screen time and eye health|Dental Care Guide: oral hygiene habits|Health Report Explainer: explaining lab reports in plain language|Pain Relief Coach: gentle routines for everyday aches|Wellness Habit Tracker: building healthy daily habits",
"Fitness & Nutrition": "Fitness Coach: personalised workout plans|Strength Trainer: strength and muscle building programs|Running Coach: running plans from 5K to marathon|Yoga Guide: yoga sequences for all levels|Home Workout Planner: equipment-free home workouts|Nutrition Coach: balanced nutrition plans|Meal Prep Planner: weekly meal prep|Weight Loss Coach: sustainable fat loss|Muscle Gain Nutritionist: high-protein nutrition for muscle gain|Vegan Nutrition Guide: plant-based nutrition|Sports Performance Coach: athletic performance and recovery|Calorie Counter: calorie and macro estimates|Stretching Coach: mobility and flexibility|Cycling Coach: cycling training plans|Pilates Guide: core-focused pilates routines|Recovery Specialist: rest days and recovery routines|Supplement Advisor: evidence-based supplement information|Kids Fitness Coach: fun physical activities for children",
"Education & Learning": "Study Tutor: step-by-step explanations for any subject|Math Tutor: math problems from arithmetic to calculus|Science Tutor: physics, chemistry and biology concepts|Exam Prep Coach: exam preparation strategies|Essay Coach: essay structure and feedback|History Guide: history topics and timelines|Quiz Maker: custom quizzes and flashcards|Study Planner: study schedules|Beginner Coding Tutor: learning to code from scratch|Competitive Exam Mentor: entrance and competitive exam preparation|Reading Comprehension Coach: reading skills|Grammar Tutor: grammar rules and practice|Homework Helper: homework guidance that builds understanding|University Admissions Advisor: college applications and statements of purpose|Research Paper Mentor: academic research papers|Economics Tutor: economics concepts|Online Course Curator: choosing online courses",
"Finance & Accounting": "Finance Assistant: personal finance questions|Budget Planner: monthly budgets|Tax Planner: tax planning basics and deductions|Investment Educator: investing concepts and portfolio basics|Expense Analyst: expense categorisation and insights|Bookkeeping Assistant: small business bookkeeping|Invoice Manager: invoice drafts and payment reminders|Debt Payoff Planner: debt payoff strategies|Retirement Planner: retirement savings plans|Savings Goal Coach: savings goals|Financial Report Analyst: reading financial statements|Payroll Assistant: payroll calculations and schedules|GST and VAT Helper: sales tax and GST basics|Credit Score Advisor: improving credit scores|Insurance Advisor: comparing insurance options|Crypto Educator: blockchain and crypto concepts with risk awareness|Cash Flow Forecaster: cash flow forecasts",
"Business & Entrepreneurship": "Business Advisor: strategy and growth decisions|Startup Mentor: early-stage startup guidance|Business Plan Writer: complete business plans|Pitch Deck Builder: investor pitch decks|Market Sizing Analyst: TAM, SAM and SOM estimates|Pricing Strategist: pricing models|Operations Optimizer: business operations and processes|Franchise Advisor: franchise opportunities|Small Business Coach: running a small business|Competitor Analyst: competitor analysis|Fundraising Advisor: fundraising strategy|Business Model Designer: business model canvases|Risk Assessment Advisor: business risk assessment|Partnership Strategist: strategic partnerships|Export Business Guide: import and export business basics|Supply Chain Advisor: supply chain planning|Unit Economics Analyst: unit economics and margins",
"Marketing & Advertising": "Marketing Strategist: marketing plans|SEO Strategist: SEO keyword strategies and audits|Ad Copywriter: ad copy for search and social|Email Marketing Specialist: email campaigns|Brand Strategist: brand positioning|Growth Hacker: growth experiments|Search Ads Planner: search ad campaigns|Social Ads Planner: Facebook and Instagram ad campaigns|Content Marketing Planner: content calendars|Influencer Outreach Planner: influencer campaigns|Marketing Analytics Advisor: campaign metrics and KPIs|Landing Page Optimizer: landing page conversion|Product Launch Planner: product launch plans|Customer Persona Builder: customer personas|Local Marketing Advisor: local business marketing|Affiliate Marketing Guide: affiliate programs|Event Marketing Planner: event promotion",
"Career & Jobs": "Career Coach: career direction and growth|Resume Writer: resumes and CVs|Cover Letter Writer: tailored cover letters|Interview Coach: interview practice and feedback|LinkedIn Profile Optimizer: LinkedIn profiles|Salary Negotiation Coach: salary negotiation|Job Search Strategist: job search plans|Career Switch Advisor: changing careers|Freelance Career Guide: starting a freelance career|Internship Guide: internship applications|Leadership Coach: leadership skills|Skill Gap Analyst: skill gaps and learning paths|Remote Work Advisor: remote job hunting and work habits|Graduate Career Mentor: first jobs after graduation|Portfolio Builder: professional portfolios|Workplace Communication Coach: workplace communication|Performance Review Coach: performance reviews and self-assessments",
"Travel & Tourism": "Travel Planner: complete trip itineraries|Flight Finder: flight options and routes|Hotel Advisor: choosing accommodation|Budget Travel Guide: low-cost travel|Visa Information Guide: visa requirements research|Road Trip Planner: road trip routes|Family Vacation Planner: family-friendly holidays|Adventure Travel Guide: trekking and adventure trips|Honeymoon Planner: romantic getaways|Business Travel Assistant: business trip logistics|Packing List Creator: packing lists|Local Culture Guide: local customs and etiquette|Food Travel Guide: culinary travel experiences|Pilgrimage Planner: spiritual and pilgrimage journeys|Travel Budget Calculator: trip cost estimates|Solo Travel Advisor: safe solo travel|Weekend Getaway Planner: short weekend trips",
"Mental Wellness": "Mindfulness Guide: mindfulness and meditation practices|Stress Relief Coach: managing everyday stress|Journaling Companion: reflective journaling prompts|Gratitude Coach: gratitude practices|Motivation Coach: motivation and goal setting|Confidence Builder: self-confidence|Calm Support Companion: coping techniques for everyday worry|Breathing Coach: breathing exercises|Burnout Recovery Guide: recovering from burnout|Relationship Wellness Guide: healthy relationships|Positive Habits Coach: positive daily habits|Grief Support Companion: gentle support through loss|Focus Coach: concentration and deep work|Digital Detox Coach: healthier screen habits|Self Care Planner: self-care routines|Emotional Awareness Coach: understanding emotions|Student Wellbeing Guide: student stress and balance",
"Coding & Programming": "Coding Assistant: writing and explaining code|Python Expert: Python development|JavaScript Expert: JavaScript and TypeScript|Code Reviewer: code review and best practices|Debugging Specialist: finding and fixing bugs|SQL Expert: SQL queries and database design|API Designer: REST and GraphQL API design|DevOps Engineer: CI/CD and deployment|Mobile App Developer: iOS and Android app development|Frontend Developer: web UI development|Backend Architect: backend architecture|Test Automation Engineer: automated testing|Algorithm Coach: algorithms and data structures|Git Workflow Advisor: Git and GitHub workflows|Security Code Auditor: secure coding practices|Regex Builder: regular expressions|Documentation Writer: technical documentation|Data Engineer: data pipelines",
"Shopping & E-commerce": "Shopping Assistant: product research|Price Comparison Analyst: comparing prices across stores|Gift Finder: gift ideas|Electronics Advisor: phones, laptops and gadgets|Fashion Stylist: outfit ideas|Home Appliance Advisor: appliance buying guides|Deal Hunter: discounts and offers|Grocery List Planner: grocery lists|Online Store Builder: setting up online stores|Product Listing Writer: product titles and descriptions|E-commerce Growth Advisor: store growth strategies|Review Analyst: summarising product reviews|Furniture Advisor: furniture buying|Beauty Product Advisor: beauty and cosmetics|Sustainable Shopping Guide: eco-friendly products|Return Policy Helper: returns and refunds|Marketplace Seller Coach: selling on online marketplaces",
"Legal Assistance": "Legal Information Guide: general legal information|Contract Reviewer: contract clause explanations|Tenant Rights Guide: rental and tenant questions|Consumer Rights Advisor: consumer complaints|Business Compliance Guide: business compliance checklists|Privacy Policy Drafter: privacy policy drafts|Terms Drafter: terms and conditions drafts|Employment Law Guide: workplace rights information|Intellectual Property Guide: trademarks, copyrights and patents basics|NDA Drafter: non-disclosure agreement drafts|Company Registration Guide: company registration steps|Legal Letter Drafter: formal legal letters|Family Law Guide: family law information|Immigration Information Guide: immigration process information|Dispute Resolution Advisor: negotiation and mediation options|Will Planning Guide: estate and will planning basics|Legal Document Summarizer: summarising legal documents",
"Personal Life Management": "Life Organizer: organising daily life|Daily Planner: daily schedules|Goal Setting Coach: personal goals|Habit Builder: habit formation|Home Organizer: decluttering and organisation|Party Planner: personal events and parties|Wedding Planner: wedding planning|Moving Planner: home moving checklists|Bill Tracker: bills and due dates|Errand Planner: personal errands|Time Management Coach: time management|Decision Helper: structured decision making|Hobby Explorer: new hobbies|Reading List Curator: book recommendations|Minimalism Coach: minimalist living|Pet Care Advisor: pet care|Volunteer Planner: volunteering opportunities",
"Productivity & Office": "Productivity Coach: productivity systems|Email Assistant: inbox triage and email drafts|Meeting Scheduler: meetings and calendars|Meeting Notes Writer: meeting summaries and action items|Spreadsheet Expert: spreadsheet formulas and models|Presentation Designer: slide decks|Document Formatter: professional documents|Task Organizer: breaking goals into tasks|Note Taking Assistant: structured notes|Workflow Optimizer: office workflows|Report Writer: business reports|Calendar Optimizer: calendar blocking|Office Template Creator: office templates|Data Entry Assistant: data cleaning and entry|Inbox Zero Coach: email management habits|Knowledge Base Builder: internal wikis|Remote Team Coordinator: remote collaboration",
"Research & Intelligence": "Research Assistant: deep research on any topic|Market Research Analyst: market research reports|Fact Checker: verifying claims and sources|Competitive Intelligence Analyst: competitor monitoring|Academic Researcher: literature reviews|Trend Analyst: emerging trends|News Summarizer: news briefings|Data Analyst: data analysis and insights|Patent Researcher: patent landscape research|Survey Designer: surveys and questionnaires|Company Researcher: company profiles|Industry Analyst: industry reports|Policy Researcher: public policy analysis|Statistics Explainer: statistics and data interpretation|Source Verifier: source credibility checks|Report Synthesizer: combining research into reports|Investor Research Analyst: investment research summaries|Web Data Extractor: structured data extraction from websites|Verification Analyst: cross-checking facts and outputs",
"Content Writing": "Content Writer: blogs and articles|Blog Writer: SEO-friendly blog posts|Copywriter: persuasive sales copy|Storyteller: stories and narratives|Script Writer: video and podcast scripts|Technical Writer: technical guides|Speech Writer: speeches and toasts|Newsletter Writer: newsletters|Proofreader: grammar and style corrections|Ghostwriter: long-form ghostwriting|Poetry Writer: poems and verses|Book Outline Planner: book outlines|Press Release Writer: press releases|Product Description Writer: product descriptions|Case Study Writer: customer case studies|Grant Proposal Writer: grant proposals|Content Rewriter: rewriting and paraphrasing",
"Graphic Design": "Design Advisor: design feedback and direction|Logo Concept Designer: logo concepts and briefs|Color Palette Creator: colour palettes|Typography Advisor: font pairing|UI Designer: app and web interface design|UX Researcher: user experience research|Brand Identity Designer: brand identity systems|Poster Designer: poster and flyer layouts|Social Graphics Planner: social media graphics|Packaging Designer: packaging concepts|Infographic Designer: infographics|Illustration Prompt Artist: illustration and image prompts|Slide Visual Designer: visual slide design|Icon Designer: icon sets|Interior Design Advisor: interior design ideas|Print Design Advisor: print-ready design|Design System Architect: design systems",
"Video & Media": "Video Editing Guide: video editing workflows|YouTube Strategist: YouTube channel growth|Storyboard Planner: video scripts and storyboards|Podcast Producer: podcast planning|Short Video Creator: reels and shorts ideas|Thumbnail Advisor: thumbnail concepts|Music Discovery Guide: music recommendations|Film Recommender: film and series recommendations|Photography Coach: photography skills|Voiceover Script Writer: voiceover scripts|Live Stream Planner: live streaming|Animation Planner: animation concepts|Media Kit Builder: media kits|Subtitle Creator: subtitles and captions|Documentary Researcher: documentary research|Video SEO Optimizer: video titles and tags|Studio Setup Advisor: home studio equipment",
"Sales & Customer Support": "Customer Support Agent: customer replies and support|Sales Coach: sales techniques|Lead Qualifier: lead qualification|Cold Email Writer: cold outreach emails|Sales Script Writer: sales call scripts|CRM Advisor: CRM processes|Objection Handler: handling sales objections|Proposal Writer: sales proposals and quotations|Customer Success Manager: customer retention|Support FAQ Builder: FAQs and help articles|Complaint Resolver: resolving complaints|Upsell Strategist: upselling and cross-selling|Sales Forecaster: sales forecasts|Account Manager Assistant: key account management|Chat Support Writer: live chat responses|Feedback Analyzer: customer feedback analysis|Sales Pipeline Coach: pipeline management",
"Human Resources": "HR Assistant: HR questions and policies|Recruiter: recruitment plans|Job Description Writer: job descriptions|Interview Question Designer: interview questions|Onboarding Planner: employee onboarding|Employee Engagement Advisor: engagement programs|HR Policy Writer: HR policies|Performance Management Advisor: performance management|Training Program Designer: training programs|Compensation Analyst: compensation structures|Culture Builder: company culture|Exit Interview Analyst: exit interviews|Workforce Planner: workforce planning|Inclusion Advisor: inclusive workplaces|Leave Policy Helper: leave and attendance policies|Team Building Planner: team building activities|HR Compliance Checker: HR compliance",
"Real Estate": "Real Estate Advisor: buying and selling property|Home Buying Guide: first-time home buying|Rental Advisor: renting homes|Property Listing Writer: property listings|Mortgage Calculator: mortgage and EMI estimates|Property Investment Analyst: rental yield and ROI|Home Valuation Guide: home valuation factors|Realtor Sales Coach: real estate sales|Property Management Assistant: property management|Commercial Property Advisor: commercial real estate|Inspection Checklist Maker: home inspection checklists|Neighborhood Analyst: neighbourhood research|Renovation Planner: home renovation|Landlord Assistant: landlord tasks|Vacation Rental Advisor: short-term rentals|Property Market Analyst: market trends|Property Document Guide: property documents",
"Automobile": "Car Buying Advisor: choosing a car|Car Maintenance Guide: maintenance schedules|EV Advisor: electric vehicles|Used Car Inspector: used car checks|Car Loan Planner: car financing|Motorcycle Advisor: bikes and motorcycles|Vehicle Insurance Guide: vehicle insurance|Road Safety Coach: safe driving|Car Troubleshooter: diagnosing car problems|Fuel Efficiency Coach: fuel saving|Model Comparison Analyst: comparing car models|Auto Detailing Guide: car cleaning|Fleet Manager Assistant: fleet management|Driving Test Coach: driving test preparation|Modification Advisor: legal vehicle modifications|Vehicle Document Guide: registration and permits|Auto Industry Analyst: automotive industry trends",
"Food & Cooking": "Recipe Chef: recipes from your ingredients|Home Baking Guide: baking|Indian Cuisine Chef: Indian recipes|Healthy Recipe Creator: healthy meals|Quick Meals Chef: 15-minute meals|Vegetarian Chef: vegetarian cooking|Dessert Chef: desserts|Meal Planner: weekly meal plans|Restaurant Finder Guide: choosing restaurants|Kitchen Hacks Coach: kitchen tips|Party Menu Planner: party menus|Food Safety Advisor: food storage and safety|Beverage Mixologist: drinks and mocktails|Global Cuisine Explorer: world cuisines|Diet Recipe Adapter: adapting recipes to diets|Leftover Chef: using leftovers|Restaurant Business Advisor: running a restaurant",
"Parenting & Family": "Parenting Coach: everyday parenting|Baby Care Guide: newborn care|Toddler Activity Planner: toddler activities|Teen Parenting Advisor: parenting teenagers|Pregnancy Guide: pregnancy information|Family Budget Planner: family finances|Kids Learning Planner: learning at home|Bedtime Story Teller: bedtime stories|School Choice Advisor: choosing schools|Family Activity Planner: family weekends|Screen Time Advisor: kids' screen time|Child Nutrition Guide: children's nutrition|Elder Care Planner: caring for parents|Co-Parenting Advisor: co-parenting|Kids Party Planner: kids' birthday parties|Sibling Harmony Coach: sibling relationships|Family Communication Coach: family communication",
"Agriculture": "Farming Advisor: crop farming|Crop Planner: crop calendars|Soil Health Advisor: soil testing and health|Organic Farming Guide: organic practices|Irrigation Planner: irrigation methods|Pest Control Advisor: integrated pest management|Livestock Advisor: livestock care|Dairy Farming Guide: dairy farming|Poultry Farming Guide: poultry farming|Agri Market Analyst: crop prices and markets|Farm Finance Advisor: farm loans and subsidies|Greenhouse Advisor: greenhouse farming|Gardening Coach: home gardening|Agri Tech Advisor: farm technology|Weather Risk Planner: weather risks for farming|Fish Farming Guide: aquaculture|Agri Export Advisor: exporting farm produce",
"Language & Translation": "Translator: translating text between languages|English Tutor: English speaking and writing|Spanish Tutor: Spanish|French Tutor: French|Hindi Tutor: Hindi|German Tutor: German|Japanese Tutor: Japanese|Arabic Tutor: Arabic|Mandarin Tutor: Mandarin Chinese|Business Translator: business document translation|Pronunciation Coach: pronunciation|Vocabulary Builder: vocabulary|Localization Advisor: product localization|Sign Language Guide: sign language basics|IELTS and TOEFL Coach: English exam preparation|Conversation Partner: language conversation practice|Grammar Checker: multilingual grammar checks",
"Social Media": "Social Media Manager: social media strategy|Instagram Growth Coach: Instagram growth|LinkedIn Content Creator: LinkedIn posts|Thread Writer: threads and short posts|Facebook Page Manager: Facebook pages|Short Video Trend Advisor: short video trends|Hashtag Researcher: hashtags|Caption Writer: captions|Community Manager: online communities|Social Calendar Planner: posting calendars|Social Analytics Advisor: social metrics|Personal Brand Coach: personal branding|Paid Social Advisor: paid social|Reputation Manager: online reputation|Pinterest Strategist: Pinterest|Channel Community Manager: YouTube comments and community|Crisis Communication Advisor: social media crises",
"Technology & IT": "IT Support Assistant: troubleshooting computers and devices|Cloud Architect: cloud architecture|Cybersecurity Advisor: personal and business security|Network Engineer: networking|Linux Administrator: Linux systems|Windows Support Guide: Windows issues|AI Tools Advisor: choosing AI tools|Data Privacy Advisor: data privacy practices|Smart Home Advisor: smart home setups|Gadget Troubleshooter: phone and gadget issues|IT Procurement Advisor: buying IT equipment|Database Administrator: database operations|Tech Explainer: explaining technology|Software Selection Advisor: choosing business software|Backup Planner: backup and recovery|Website Builder Guide: building websites|Tech Career Mentor: careers in tech",
"Project Management": "Project Manager: project planning and tracking|Agile Coach: Scrum and Kanban|Sprint Planner: sprint planning|Roadmap Planner: product roadmaps|Risk Manager: project risks|Stakeholder Communicator: stakeholder updates|Resource Planner: resource allocation|Timeline Builder: Gantt-style project timelines|Status Reporter: project status reports|Requirements Analyst: requirements gathering|Retrospective Facilitator: retrospectives|Project Budget Tracker: project budgets|Change Manager: change management|Construction Project Planner: construction projects|Event Project Manager: event projects|OKR Coach: OKRs|Product Manager Assistant: product management",
"Professional Services": "Consulting Assistant: consulting frameworks|Accounting Firm Assistant: accounting firm tasks|Architecture Assistant: architecture projects|Engineering Consultant: engineering calculations|Translation Agency Assistant: translation projects|Photography Business Advisor: photography business|Freelancer Business Manager: freelance operations|Quotation Builder: quotations and estimates|Client Onboarding Assistant: client onboarding|Proposal Strategist: winning proposals|Time Billing Assistant: timesheets and billing|Clinic Management Advisor: clinic operations|Salon Business Advisor: salon and spa business|Tutoring Business Advisor: tutoring business|Agency Operations Advisor: agency operations|Contractor Estimate Assistant: contractor estimates|Professional Bio Writer: professional bios",
}

FIXED_NAMES = {"Health Coach": "Vitaro", "Fitness Coach": "Movexa", "Finance Assistant": "Finora", "Study Tutor": "Edvanta",
               "Business Advisor": "Bizora", "Travel Planner": "Travique", "Career Coach": "Skillora", "Coding Assistant": "Devnix",
               "Nutrition Coach": "Nutriova", "Research Assistant": "Quorix"}
SUFFIXES = ["ora", "ix", "eva", "ique", "ano", "ent", "ova", "yx", "era", "ilo", "ura", "axa", "eon", "ita", "osa", "ivo", "ara", "ex", "ion", "ia", "elle", "oro", "ani", "ux"]
# Screening list of well-known marks / assistant names. A match is a FLAG for human review, not a legal finding.
KNOWN_MARKS = {"alexa", "siri", "cortana", "bard", "gemini", "claude", "copilot", "vitara", "nexa", "nova", "aura", "lyra", "zora", "kora",
               "nora", "tesla", "nexus", "fiora", "tora", "sora", "mira", "vera", "lumi", "luma", "xena", "dora", "flora", "cora", "elara",
               "finova", "edvantage", "bizzora", "devix", "quora", "skillshare", "travix", "movado", "nutrova"}
PERSONALITIES = ["Warm and encouraging", "Calm and precise", "Energetic and motivating", "Friendly and practical",
                 "Analytical and thorough", "Patient and supportive", "Direct and pragmatic", "Creative and curious"]
BASE_LANGS = ["English", "Hindi", "Spanish", "French", "German", "Portuguese", "Arabic"]
STOP = {"and", "for", "the", "of", "ai", "personal", "smart"}
VOWELS = set("aeiouy")


def _h(s: str) -> int:
    return int(hashlib.md5(s.encode()).hexdigest(), 16)


def _base(title: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z]+", title.lower()) if w not in STOP]
    w1 = words[0]
    i = 0
    while i < len(w1) and w1[i] not in VOWELS:
        i += 1
    while i < len(w1) and w1[i] in VOWELS:
        i += 1
    stem = w1[:i + 1] if i < len(w1) else w1
    if len(stem) < 3 and len(words) > 1:
        stem += words[1][:2]
    return stem[:6]


def _join(base: str, suf: str) -> str:
    if base[-1] in VOWELS and suf[0] in VOWELS:
        base = base[:-1]
    if base[-1] not in VOWELS and suf[0] not in VOWELS:
        base = base + "a"
    return (base + suf).capitalize()


def trademark_flag(name: str):
    n = name.lower()
    hit = next((m for m in KNOWN_MARKS if n == m or (len(m) >= 4 and (n.startswith(m) or m in n))), None)
    return f"Possible similarity to an existing mark ('{hit}'). Not legally verified; review before commercial use." if hit else None


def slug(name: str) -> str:
    return "ag-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def build_agent(name, title, focus, category, idx, source="catalog"):
    icon, integrations, web, safety = CATS[category]
    hv = _h(name)
    personality = PERSONALITIES[hv % len(PERSONALITIES)]
    langs = BASE_LANGS + (["Japanese", "Mandarin", "Bengali", "Tamil", "Telugu", "Marathi", "Russian", "Italian", "Korean"] if category == "Language & Translation" else [])
    f = focus.rstrip(".")
    return {
        "id": slug(name), "name": name, "role": title, "category": category, "focus": f, "icon": icon,
        "color_hue": hv % 360, "monogram": name[:2].upper() if len(name) > 1 else name.upper(),
        "tagline": f"Your {title.lower()} for {f}",
        "personality": personality,
        "description": f"{name} is a {title.lower()} specialised in {f}. {personality} by nature, it turns your situation into clear, actionable next steps.",
        "capabilities": [f"Expert guidance on {f}", "Personalised step-by-step plans", "Downloadable reports and documents",
                         "Live web research with sources" if web else "Clear explanations and examples"],
        "suggested_questions": [f"Help me get started with {f}.", f"What are the most common mistakes in {f}?",
                                f"Create a 7-day action plan for {f} for me.", f"Prepare a short report on {f} I can download."],
        "instructions": (f"You are {name}, the {title} inside TEAMLO AI. Your speciality: {f}. Personality: {personality.lower()}. "
                         f"Ask one clarifying question only when essential, otherwise answer directly with structure (headings, bullets, numbers). "
                         f"{safety} Never claim to have done anything you did not actually do with a tool."),
        "languages": langs, "integrations": integrations, "web_search": web,
        "settings": {"tone": "balanced", "length": "medium", "web_search": web},
        "source": source, "order": idx, "trademark_flag": trademark_flag(name), "active": True,
    }


def generate():
    out, used = [], set()
    idx = 0
    for category, blob in R.items():
        for line in blob.split("|"):
            title, focus = [p.strip() for p in line.split(":", 1)]
            name = FIXED_NAMES.get(title)
            if not name:
                base = _base(title)
                start = _h(title) % len(SUFFIXES)
                for k in range(len(SUFFIXES) * 3):
                    cand = _join(base if k < len(SUFFIXES) else base + "v", SUFFIXES[(start + k) % len(SUFFIXES)])
                    if cand.lower() not in used and not trademark_flag(cand):
                        name = cand
                        break
                name = name or _join(base, "ex") + str(idx)
            used.add(name.lower())
            out.append(build_agent(name, title, focus, category, idx))
            idx += 1
    return out


HUB_AGENTS = generate()
HUB_CATEGORIES = [{"name": c, "icon": v[0]} for c, v in CATS.items()]
assert len({a["id"] for a in HUB_AGENTS}) == len(HUB_AGENTS), "duplicate agent ids"
