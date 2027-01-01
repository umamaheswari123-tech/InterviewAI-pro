import { useState } from 'react'

// Short plain-language help. English is always available; Telugu can be switched on (saved in the browser).
const HINTS = {
  home: [
    'Start with your resume, then practise a mock interview, then check your progress.',
    'ముందు రెజ్యూమె చెక్ చేయండి, తర్వాత మాక్ ఇంటర్వ్యూ ప్రాక్టీస్ చేయండి, చివరిలో ప్రోగ్రెస్ చూడండి.',
  ],
  resume: [
    'Upload your resume to get a score. A job domain, role or description is optional: add one to also see how well you match it.',
    'మీ రెజ్యూమె అప్‌లోడ్ చేయండి, స్కోర్ వస్తుంది. ఉద్యోగ వివరాలు ఇవ్వకపోయినా పర్వాలేదు. డొమైన్ లేదా రోల్ ఎంచుకుంటే ఆ ఉద్యోగానికి ఎంత సరిపోతుందో కూడా చూపిస్తుంది.',
  ],
  interview: [
    'Pick a role and answer the questions by typing or speaking. Each answer gets a score and tips. The camera is optional.',
    'ఒక రోల్ ఎంచుకుని ప్రశ్నలకు సమాధానాలు రాయండి లేదా మాట్లాడండి. ప్రతి సమాధానానికి స్కోర్, సూచనలు వస్తాయి. కెమెరా ఐచ్ఛికం.',
  ],
  adaptive: [
    'The next question gets harder or easier depending on how you answer.',
    'మీ సమాధానాలను బట్టి తర్వాతి ప్రశ్న కఠినంగా లేదా సులభంగా వస్తుంది.',
  ],
  aptitude: [
    'Maths, reasoning and English questions. Choose answers and submit to see the result.',
    'లెక్కలు, లాజికల్ రీజనింగ్, ఇంగ్లీష్ ప్రశ్నలు. సమాధానాలు ఎంచుకుని సబ్మిట్ చేయండి.',
  ],
  coding: ['Write Python code and check it against test cases.', 'పైథాన్ కోడ్ రాసి టెస్ట్ కేసులతో చెక్ చేయండి.'],
  dashboard: [
    'Your score trends, weak topics and readiness are shown here.',
    'మీ స్కోర్ల పురోగతి, బలహీన అంశాలు, రెడీనెస్ ఇక్కడ కనిపిస్తాయి.',
  ],
  revision: [
    'Questions you answered badly come back after a few days. Answer them well four times in a row and they leave the list.',
    'మీరు సరిగా చెప్పలేని ప్రశ్నలు కొన్ని రోజుల తర్వాత మళ్ళీ వస్తాయి. నాలుగు సార్లు బాగా చెప్తే అవి జాబితా నుండి వెళ్ళిపోతాయి.',
  ],
  timed: [
    'A timed test with a countdown, a question palette and optional negative marking. When time ends it is submitted automatically.',
    'సమయ పరిమితి ఉన్న టెస్ట్. టైమర్ అయిపోతే ఆటోమేటిక్‌గా సబ్మిట్ అవుతుంది. నెగెటివ్ మార్కింగ్ ఎంచుకోవచ్చు.',
  ],
  faculty: [
    'Progress numbers of your students (scores and last activity). Their answers and resume text are never shown.',
    'మీ విద్యార్థుల పురోగతి (స్కోర్లు, చివరి యాక్టివిటీ) ఇక్కడ కనిపిస్తాయి. వారి సమాధానాలు, రెజ్యూమె టెక్స్ట్ కనిపించవు.',
  ],
  simulation: [
    'Three rounds like a real placement drive: aptitude, technical and HR. At the end you get a readiness score. You may skip a round.',
    'నిజమైన ప్లేస్‌మెంట్ లాగా మూడు రౌండ్లు: ఆప్టిట్యూడ్, టెక్నికల్, హెచ్‌ఆర్. చివర్లో రెడీనెస్ స్కోర్ వస్తుంది. ఏదైనా రౌండ్ స్కిప్ చేయవచ్చు.',
  ],
}

export default function HintBox({ page }) {
  const [te, setTe] = useState(() => {
    try {
      return localStorage.getItem('iai_lang') === 'te'
    } catch {
      return false
    }
  })
  const h = HINTS[page]
  if (!h) return null
  const toggle = () => {
    const v = !te
    setTe(v)
    try {
      localStorage.setItem('iai_lang', v ? 'te' : 'en')
    } catch {
      /* private mode */
    }
  }
  return (
    <div className="hint" data-testid="hint">
      <span>💡 {te ? h[1] : h[0]}</span>
      <button type="button" className="link" onClick={toggle} aria-label="Switch hint language">
        {te ? 'English' : 'తెలుగు'}
      </button>
    </div>
  )
}
