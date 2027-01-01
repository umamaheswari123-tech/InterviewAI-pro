"""Target company: what a kind of employer, or a named company, usually tests and how to prepare.

Four general profiles (IT services, product, startup, data/AI) and five named companies. The named-company text
was summarised in December 2026 from public preparation guides and candidate reports, not from official company
documents, and hiring processes change by year and drive, so every profile carries a note saying so.
Each profile also lists focus skills, which the question selection uses to put matching questions first.
"""

PROFILES = {
    "service": {
        "name": "IT services / consulting company",
        "rounds": ["Online aptitude and reasoning test", "Coding or technical MCQ test", "Technical interview", "HR interview"],
        "focus_skills": ["sql", "dbms", "python", "data structures", "communication", "teamwork"],
        "looks_for": [
            "Strong fundamentals (OOP, DBMS, SQL, basic programming)",
            "Clear communication",
            "Willingness to learn new technology and relocate",
        ],
        "tips": [
            "Practise the aptitude round for speed and accuracy.",
            "Be ready to explain your final-year project in simple words.",
            "Prepare HR answers: strengths, weaknesses, why this company, flexibility.",
        ],
    },
    "product": {
        "name": "Product / big-tech company",
        "rounds": ["Online coding assessment", "Two or more problem-solving interviews", "Design discussion", "Behavioral round"],
        "focus_skills": ["data structures", "algorithms", "problem solving", "system design", "python"],
        "looks_for": [
            "Problem solving and clean code",
            "Time and space complexity thinking",
            "Ownership and structured (STAR) behavioral answers",
        ],
        "tips": [
            "Think aloud: state your approach before you write code.",
            "Practise coding problems daily and explain the complexity.",
            "Prepare two or three project stories in STAR format.",
        ],
    },
    "startup": {
        "name": "Startup / small company",
        "rounds": ["Short screening call", "Practical task or project walk-through", "Founder or team-lead interview"],
        "focus_skills": ["rest api", "git", "javascript", "react", "node.js", "problem solving", "time management"],
        "looks_for": ["Working projects you can show (GitHub, live demo)", "Ability to learn fast and handle many tasks", "Ownership"],
        "tips": [
            "Keep a live demo and a clean GitHub profile ready.",
            "Explain what you built yourself and the problems you solved.",
            "Show curiosity about the product and the team.",
        ],
    },
    "data_ai": {
        "name": "Data / AI company",
        "rounds": ["Take-home or online data test", "SQL and statistics interview", "Machine learning interview", "Project discussion"],
        "focus_skills": ["machine learning", "model evaluation", "statistics", "sql", "python", "data analysis", "classification"],
        "looks_for": ["Understanding of metrics and validation", "Data cleaning and SQL skills", "Clear explanation of a real ML project"],
        "tips": [
            "Know precision, recall, F1 and when accuracy misleads.",
            "Be ready to explain how you avoided overfitting and data leakage.",
            "Practise explaining a model to a non-technical person.",
        ],
    },
}

NOTE = (
    "These are general patterns for each type of employer, not an official description of any specific company. "
    "Check the company's own careers page for its current process."
)
VERIFIED = (
    "Summarised in December 2026 from public preparation guides and candidate-reported experiences, not from an official "
    "company document. Hiring processes change by year, role and drive: the mail from your placement cell or the company's careers page always wins."
)

COMPANIES = {
    "tcs": {
        "name": "TCS (Tata Consultancy Services)",
        "rounds": [
            "TCS NQT online test (a Foundation part, and an Advanced part for higher tracks)",
            "Technical interview",
            "Managerial and HR interview",
        ],
        "focus_skills": ["python", "sql", "dbms", "data structures", "communication", "teamwork"],
        "looks_for": [
            "Aptitude, reasoning and verbal ability, plus programming in the NQT",
            "Your NQT score decides the track (Ninja, Digital, Prime) you are considered for",
            "Adaptability and willingness to learn",
        ],
        "tips": [
            "Practise the NQT sections under time pressure; coding matters more for the higher tracks.",
            "Be ready to explain your final-year project and the technologies in it.",
            "Prepare calm answers for the managerial round (handling pressure, learning something new fast).",
            "TCS states that no payment is ever needed to get an offer. Ignore anyone who asks for money.",
        ],
        "sources": [
            {"title": "Unstop: TCS NQT hiring process", "url": "https://unstop.com/blog/tcs-nqt-hiring-process"},
            {"title": "FACE Prep: TCS recruitment 2026 tracks", "url": "https://faceprep.in/article/tcs-recruitment-latest-updates/"},
        ],
    },
    "infosys": {
        "name": "Infosys",
        "rounds": [
            "Online assessment (aptitude, reasoning, verbal ability, technical or coding)",
            "Technical interview",
            "HR interview (sometimes combined with the technical round)",
        ],
        "focus_skills": ["sql", "python", "data structures", "communication", "problem solving"],
        "looks_for": [
            "Problem solving and programming basics (pseudocode, SQL, OOP are often reported)",
            "Communication skills and cultural fit",
            "Questions about the projects on your resume",
        ],
        "tips": [
            "Practise pseudocode and SQL questions as well as aptitude.",
            "Prepare short, clear answers about each project on your resume.",
            "HackWithInfy is a separate coding-contest route that can lead to interviews; the standard route is the online test.",
        ],
        "sources": [
            {"title": "CCBP: Infosys recruitment process", "url": "https://www.ccbp.in/blog/articles/infosys-recruitment-process"},
            {
                "title": "Hyring: Infosys interview process 2026",
                "url": "https://hyring.com/jobseeker-toolkit/interview-questions/company/infosys",
            },
        ],
    },
    "wipro": {
        "name": "Wipro",
        "rounds": ["Elite National Talent Hunt (NTH, also written NLTH) online test", "Technical interview", "HR interview"],
        "focus_skills": ["python", "sql", "data structures", "communication", "problem solving"],
        "looks_for": [
            "A pass in the online test, whose sections are reported to include aptitude, written English and coding",
            "Programming fundamentals and your projects",
            "Communication and willingness to learn",
        ],
        "tips": [
            "Practise aptitude and a short written-English task; the exact test mix changes by year.",
            "Revise arrays, strings, sorting and searching for the coding part.",
            "Wipro states it never charges candidates any fee at any stage.",
        ],
        "sources": [
            {
                "title": "FACE Prep: Wipro recruitment process 2026",
                "url": "https://faceprep.in/article/crack-wipros-recruitment-process-in-2025-face-prep/",
            },
            {"title": "GUVI: What is Wipro Elite NTH", "url": "https://www.guvi.in/blog/what-is-wipro-elite-nth/"},
        ],
    },
    "cognizant": {
        "name": "Cognizant (GenC)",
        "rounds": [
            "Application and screening",
            "Communication assessment",
            "Aptitude assessment",
            "Technical assessment (a skill cluster such as Java or Python with SQL)",
            "Technical and HR interview",
        ],
        "focus_skills": ["python", "sql", "oop", "communication", "problem solving"],
        "looks_for": [
            "Spoken and written communication (it has its own assessment)",
            "Aptitude and logical reasoning",
            "Programming and database fundamentals in your chosen skill cluster",
        ],
        "tips": [
            "Do not skip communication practice: it is a separate round, not only an interview topic.",
            "Pick the skill cluster you know best and practise coding plus SQL queries in it.",
            "GenC has several tracks (GenC, GenC Elevate, GenC Next); follow the rounds in your own assessment email.",
        ],
        "sources": [
            {"title": "GUVI: Cognizant GenC hiring process", "url": "https://www.guvi.in/blog/cognizant-genc-hiring-process/"},
            {"title": "Unstop: Cognizant recruitment process", "url": "https://unstop.com/blog/cognizant-recruitment-process"},
        ],
    },
    "accenture": {
        "name": "Accenture",
        "rounds": [
            "Communication assessment",
            "Cognitive ability test (critical reasoning, abstract reasoning, verbal)",
            "Technical assessment",
            "Coding assessment",
            "Technical interview",
            "HR interview",
        ],
        "focus_skills": ["sql", "python", "data structures", "communication", "problem solving"],
        "looks_for": [
            "English communication and reasoning ability",
            "Core technical knowledge (programming, DBMS, OS, networking basics)",
            "Coding ability and behavioral answers",
        ],
        "tips": [
            "Practise reasoning puzzles and verbal ability as much as coding.",
            "Use the STAR format (Situation, Task, Action, Result) for behavioral questions.",
            "Be ready to answer 'Why Accenture?' and to explain your project.",
            "Accenture states that it never asks for payment during recruitment.",
        ],
        "sources": [
            {
                "title": "FACE Prep: Accenture selection process 2026",
                "url": "https://faceprep.in/article/accenture-recruitment-process-for-freshers-accenture-selection-process/",
            },
            {"title": "GUVI: Accenture selection process", "url": "https://www.guvi.in/blog/accenture-selection-process/"},
        ],
    },
}
for _k, _v in COMPANIES.items():
    _v["kind"] = "company"
    _v["verified"] = VERIFIED
for _k, _v in PROFILES.items():
    _v.setdefault("kind", "type")

ALL = {**PROFILES, **COMPANIES}
VALID_IDS = tuple(ALL)


def list_profiles():
    return [{"id": k, "name": v["name"], "kind": v["kind"]} for k, v in ALL.items()]


def get_profile(company_type):
    p = ALL.get(company_type or "")
    if not p:
        return None
    return {"id": company_type, **p, "note": p.get("verified", NOTE)}


def focus_weights(company_type):
    """Skill -> weight for question selection (1 = a gentle nudge)."""
    p = ALL.get(company_type or "")
    return {s: 1 for s in p["focus_skills"]} if p else {}
