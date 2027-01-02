import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, render, screen, waitFor, within, cleanup } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../src/App'
import ErrorBoundary from '../src/components/ErrorBoundary'
import { encodeWav, downsample } from '../src/audio'
import { LineChart } from '../src/components/ui'
import { mockFetch, USER, ADMIN } from './helpers'

const nav = (name) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })

const baseRoutes = (user = USER) => ({
  'GET /api/me': () => user,
  'GET /api/roles': () => ['Cloud Engineer', 'ML Engineer', 'Python Developer'],
  'GET /api/capabilities': () => ({ camera_check: true, voice_transcription: false, code_execution: true }),
  'GET /api/categories': () => [
    {
      id: 1,
      name: 'ML Engineer',
      jd_text: 'Need python and scikit-learn',
      domain: 'AI & Machine Learning',
      interview_role: 'ML Engineer',
    },
    {
      id: 2,
      name: 'Cloud Engineer',
      jd_text: 'Need aws and terraform',
      domain: 'Cloud & DevOps',
      interview_role: 'Cloud Engineer',
    },
  ],
})

async function loginAs(user, extra = {}) {
  localStorage.setItem('iai_token', 'tok')
  mockFetch({ ...baseRoutes(user), ...extra })
  vi.resetModules()
  const { default: FreshApp } = await import('../src/App')
  render(<FreshApp />)
  await screen.findByText(/Start here in 3 steps/i)
}

describe('authentication', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('shows the login form first and surfaces API errors', async () => {
    mockFetch({ 'POST /api/auth/login': () => [401, { detail: 'Invalid username or password.' }] })
    render(<App />)
    await userEvent.type(await screen.findByLabelText(/Username/), 'bob')
    await userEvent.type(screen.getByLabelText(/^Password/), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Login' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password.')
  })

  it('logs in, stores the token and shows the app', async () => {
    mockFetch({ 'POST /api/auth/login': () => ({ token: 'abc', user: USER }) })
    render(<App />)
    await userEvent.type(await screen.findByLabelText(/Username/), 'bob')
    await userEvent.type(screen.getByLabelText(/^Password/), 'Goodpass1')
    await userEvent.click(screen.getByRole('button', { name: 'Login' }))
    expect(await screen.findByText(/Start here in 3 steps/i)).toBeInTheDocument()
    expect(localStorage.getItem('iai_token')).toBe('abc')
  })

  it('register tab asks for confirm password and shows validation errors', async () => {
    mockFetch({ 'POST /api/auth/register': () => [400, { detail: 'Password must be at least 8 characters.' }] })
    render(<App />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Register' }))
    await userEvent.type(screen.getByLabelText(/Username/), 'newuser')
    await userEvent.type(screen.getByLabelText(/^Email/), 'a@b.co')
    await userEvent.type(screen.getByLabelText(/^Password/), 'short')
    await userEvent.type(screen.getByLabelText(/Confirm password/), 'short')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('at least 8 characters')
  })

  it('logs out automatically when the API says the session expired', async () => {
    await loginAs(USER, { 'GET /api/dashboard': () => [401, { detail: 'Session expired. Please log in again.' }] })
    await userEvent.click(nav(/Progress Dashboard/))
    expect(await screen.findByRole('button', { name: 'Login' })).toBeInTheDocument()
    expect(localStorage.getItem('iai_token')).toBeNull()
  })

  it('restores a saved session and hides the Admin Panel from normal users', async () => {
    await loginAs(USER)
    expect(screen.queryByRole('button', { name: /Admin Panel/ })).toBeNull()
  })
})

describe('resume analyzer', () => {
  it('uploads a resume, fills the JD from a category template and shows the analysis', async () => {
    const analysis = {
      resume_score: {
        score: 74,
        grade: 'Good',
        summary: 'Good resume.',
        top_fixes: ['Add 4+ numbers: model accuracy.'],
        categories: [
          {
            name: 'Contact & online presence',
            score: 11,
            max: 15,
            checks: [
              { name: 'Email address', status: 'pass', points: 4, max: 4, why: 'Recruiters need it.', fix: null },
              {
                name: 'Phone number',
                status: 'fail',
                points: 0,
                max: 4,
                why: 'Many recruiters call first.',
                fix: 'Add your phone number at the top.',
              },
            ],
          },
        ],
      },
      target: { source: 'job description', label: 'ML Engineer' },
      suggested_roles: [
        {
          role: 'ML Engineer',
          domain: 'AI & Machine Learning',
          interview_role: 'ML Engineer',
          match: 77,
          matched: ['python'],
          missing: ['docker'],
        },
        { role: 'Tiny Role', domain: 'X', interview_role: '', match: 5, matched: [], missing: [] },
      ],
      result: {
        final_score: 72.5,
        skill_overlap_score: 66.7,
        tfidf_score: 3,
        text_match_score: 15,
        matched_skills: ['python'],
        missing_skills: ['docker'],
        extra_skills: ['git'],
        warning: null,
        soft_skills_in_job: ['communication'],
        soft_skills_in_resume: [],
      },
      resume_skills: ['python', 'git'],
      skills_by_category: { 'Programming Languages': ['python'] },
      profile: {
        degrees: ['B.Tech'],
        cgpa: 7.75,
        organizations: ['Visvodaya Institute'],
        locations: [],
        years: [2027],
        engine: 'regex',
      },
      resources: { docker: [{ title: 'Docker Get Started', url: 'https://docs.docker.com/get-started/' }] },
      level: 'fresher',
      level_reason: 'a degree is listed',
    }
    let sent
    await loginAs(USER, {
      'POST /api/resume/analyze': (body) => {
        sent = body
        return analysis
      },
    })
    await userEvent.click(nav(/Resume Analyzer/))
    await userEvent.selectOptions(await screen.findByLabelText('Job role template'), 'ML Engineer')
    expect(screen.getByPlaceholderText(/Paste the job description/)).toHaveValue('Need python and scikit-learn')
    const file = new File(['%PDF-fake'], 'resume.pdf', { type: 'application/pdf' })
    await userEvent.upload(screen.getByLabelText('Resume file'), file)
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    expect((await screen.findAllByText('72.5%')).length).toBeGreaterThan(0)
    expect(screen.getByText(/Analysis complete/)).toBeInTheDocument()
    expect(screen.getByTestId('resume-score')).toHaveTextContent('Your resume score: 74/100')
    expect(screen.getByTestId('job-match')).toHaveTextContent('Job match: ML Engineer')
    expect(screen.getByText(/Soft skills are not counted/)).toBeInTheDocument()
    expect(screen.getByText(/Fix: Add your phone number/)).toBeInTheDocument()
    expect(screen.getByText('B.Tech', { exact: false })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Docker Get Started' })).toHaveAttribute(
      'href',
      'https://docs.docker.com/get-started/',
    )
    expect(sent.get('jd_text')).toBe('Need python and scikit-learn')
    expect(sent.get('role')).toBe('ML Engineer')
    expect(sent.get('domain')).toBe('AI & Machine Learning')
    expect(sent.get('file').name).toBe('resume.pdf')
  })

  it('only a file is required: a resume score is shown with no job domain, role or description', async () => {
    let sent
    const noTarget = {
      resume_score: {
        score: 74,
        grade: 'Good',
        summary: 'Good resume.',
        top_fixes: ['Add 4+ numbers: model accuracy.'],
        categories: [
          {
            name: 'Contact & online presence',
            score: 11,
            max: 15,
            checks: [
              { name: 'Email address', status: 'pass', points: 4, max: 4, why: 'Recruiters need it.', fix: null },
              {
                name: 'Phone number',
                status: 'fail',
                points: 0,
                max: 4,
                why: 'Many recruiters call first.',
                fix: 'Add your phone number at the top.',
              },
            ],
          },
        ],
      },
      target: null,
      suggested_roles: [
        {
          role: 'ML Engineer',
          domain: 'AI & Machine Learning',
          interview_role: 'ML Engineer',
          match: 77,
          matched: ['python'],
          missing: ['docker'],
        },
        { role: 'Tiny Role', domain: 'X', interview_role: '', match: 5, matched: [], missing: [] },
      ],
      result: null,
      resume_skills: ['python'],
      skills_by_category: {},
      profile: { degrees: [], cgpa: null, organizations: [], locations: [], years: [], engine: 'regex' },
      resources: {},
      level: 'fresher',
      level_reason: 'x',
    }
    await loginAs(USER, {
      'POST /api/resume/analyze': (body) => {
        sent = body
        return noTarget
      },
    })
    await userEvent.click(nav(/Resume Analyzer/))
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('upload your resume')
    await userEvent.upload(screen.getByLabelText('Resume file'), new File(['x'], 'r.txt', { type: 'text/plain' }))
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    expect(await screen.findByTestId('resume-score')).toHaveTextContent('74/100')
    expect(screen.queryByTestId('job-match')).toBeNull()
    expect(screen.getByText(/No target chosen/)).toBeInTheDocument()
    expect(sent.get('jd_text')).toBe('')
    expect(sent.get('role')).toBe('')
    // suggested roles: only roles with 20% or more are listed
    const fits = screen.getByTestId('suggested-roles')
    expect(fits).toHaveTextContent('ML Engineer')
    expect(fits).not.toHaveTextContent('Tiny Role')
  })

  it('a domain alone is enough: it is sent to the server and the domain filters the role list', async () => {
    let sent
    await loginAs(USER, {
      'POST /api/resume/analyze': (body) => {
        sent = body
        return {
          resume_score: {
            score: 74,
            grade: 'Good',
            summary: 'Good resume.',
            top_fixes: ['Add 4+ numbers: model accuracy.'],
            categories: [
              {
                name: 'Contact & online presence',
                score: 11,
                max: 15,
                checks: [
                  { name: 'Email address', status: 'pass', points: 4, max: 4, why: 'Recruiters need it.', fix: null },
                  {
                    name: 'Phone number',
                    status: 'fail',
                    points: 0,
                    max: 4,
                    why: 'Many recruiters call first.',
                    fix: 'Add your phone number at the top.',
                  },
                ],
              },
            ],
          },
          target: { source: 'job domain', label: 'Cloud & DevOps' },
          suggested_roles: [
            {
              role: 'ML Engineer',
              domain: 'AI & Machine Learning',
              interview_role: 'ML Engineer',
              match: 77,
              matched: ['python'],
              missing: ['docker'],
            },
            { role: 'Tiny Role', domain: 'X', interview_role: '', match: 5, matched: [], missing: [] },
          ],
          result: {
            final_score: 60,
            skill_overlap_score: 60,
            tfidf_score: 2,
            text_match_score: 10,
            matched_skills: [],
            missing_skills: ['aws'],
            extra_skills: [],
            warning: null,
            soft_skills_in_job: [],
            soft_skills_in_resume: [],
          },
          resume_skills: [],
          skills_by_category: {},
          profile: { degrees: [], cgpa: null, organizations: [], locations: [], years: [], engine: 'regex' },
          resources: {},
          level: 'fresher',
          level_reason: 'x',
        }
      },
    })
    await userEvent.click(nav(/Resume Analyzer/))
    await userEvent.selectOptions(await screen.findByLabelText('Job domain'), 'Cloud & DevOps')
    const roleSelect = screen.getByLabelText('Job role template')
    expect(within(roleSelect).getByRole('option', { name: 'Cloud Engineer' })).toBeInTheDocument()
    expect(within(roleSelect).queryByRole('option', { name: 'ML Engineer' })).toBeNull()
    await userEvent.upload(screen.getByLabelText('Resume file'), new File(['x'], 'r.txt', { type: 'text/plain' }))
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    expect(await screen.findByTestId('job-match')).toHaveTextContent('Job match: Cloud & DevOps')
    expect(sent.get('domain')).toBe('Cloud & DevOps')
    expect(sent.get('role')).toBe('')
  })
})

describe('mock interview', () => {
  it('runs the full flow: start (resume-targeted), answer, submit, results, PDF', async () => {
    let started, submitted
    await loginAs(USER, {
      'POST /api/resume/analyze': () => ({
        resume_score: { score: 62, grade: 'Needs improvement', summary: 's', top_fixes: [], categories: [] },
        target: { source: 'job description', label: 'x' },
        suggested_roles: [],
        result: {
          final_score: 50,
          skill_overlap_score: 50,
          tfidf_score: 20,
          text_match_score: 40,
          matched_skills: ['python'],
          missing_skills: ['docker'],
          extra_skills: [],
          warning: null,
        },
        resume_skills: ['python'],
        skills_by_category: {},
        profile: { degrees: [], cgpa: null, organizations: [], locations: [], years: [], engine: 'regex' },
        resources: {},
        level: 'fresher',
        level_reason: 'a degree (B.Tech) is listed and no 2+ years of work experience was found',
        resume_tips: {
          score: 62,
          tips: [
            { level: 'missing', tip: 'Add a phone number so recruiters can reach you.' },
            { level: 'good', tip: 'Email address found.' },
          ],
        },
      }),
      'POST /api/interview/start': (b) => {
        started = b
        return {
          role: b.role,
          targeted: 1,
          questions: [
            { id: 'py01', role: b.role, type: 'technical', difficulty: 'easy', question: 'What is a list?' },
            { id: 'py02', role: b.role, type: 'technical', difficulty: 'easy', question: 'What is a dict?' },
          ],
        }
      },
      'POST /api/interview/submit': (b) => {
        submitted = b
        return {
          session_id: 7,
          summary: {
            avg_overall_score: 88.5,
            avg_relevance: 90,
            avg_confidence: 80,
            avg_clarity: 95,
            avg_communication: 77,
            voice_answers: 1,
          },
          evaluations: [
            {
              question: 'What is a list?',
              overall_score: 90,
              relevance_score: 95,
              keyword_coverage: 100,
              confidence_score: 80,
              clarity_score: 99,
              matched_keywords: ['mutable'],
              missed_keywords: [],
              feedback: ['Strong answer.'],
              communication_score: 77,
              speech: { wpm: 120, pace_label: 'good', pause_count: 1, longest_pause_s: 0.9 },
            },
            {
              question: 'What is a dict?',
              overall_score: 87,
              relevance_score: 85,
              keyword_coverage: 80,
              confidence_score: 80,
              clarity_score: 90,
              matched_keywords: [],
              missed_keywords: ['hash'],
              feedback: ['Mention hashing.'],
            },
          ],
          model_answers: { py01: 'A list is mutable.', py02: 'A dict maps keys.' },
          practice_topics: [
            {
              topic: 'hash',
              resources: [{ title: 'Search: hash tutorial', url: 'https://www.google.com/search?q=hash' }],
            },
          ],
        }
      },
    })
    // run analyzer first so the "target resume" option is enabled
    await userEvent.click(nav(/Resume Analyzer/))
    await userEvent.type(screen.getByPlaceholderText(/Paste the job description/), 'python docker')
    await userEvent.upload(screen.getByLabelText('Resume file'), new File(['x'], 'r.pdf', { type: 'application/pdf' }))
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    await screen.findByText(/Analysis complete/)
    expect(screen.getByTestId('resume-score')).toHaveTextContent('62/100')
    expect(screen.getByText(/Experience level:/)).toBeInTheDocument()

    await userEvent.click(nav(/Mock Interview/))
    const target = await screen.findByLabelText(/Target my resume analysis/)
    expect(target).not.toBeDisabled()
    await userEvent.click(target)
    await userEvent.click(screen.getByRole('button', { name: /Start New Mock Interview/ }))
    expect(await screen.findByText(/1 of 2 questions were selected from your resume/)).toBeInTheDocument()
    expect(started.use_resume).toBe(true)
    expect(started.matched_skills).toEqual(['python'])
    expect(started.missing_skills).toEqual(['docker'])

    await userEvent.type(screen.getByLabelText('Your answer to Q1'), 'A list is a mutable ordered collection.')
    await userEvent.click(screen.getByRole('button', { name: /Submit All Answers/ }))
    expect(await screen.findByText('88.5%')).toBeInTheDocument()
    expect(submitted.answers[0]).toMatchObject({
      id: 'py01',
      answer: 'A list is a mutable ordered collection.',
      speech: null,
    })
    expect(submitted.answers[1].answer).toBe('')
    expect(screen.getByText('Communication (voice)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Search: hash tutorial/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Q1: What is a list\?/ }))
    expect(screen.getByText(/120 words\/min/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Download this session as a PDF/ })).toBeInTheDocument()
  })

  it('the resume option stays disabled until the analyzer has run', async () => {
    await loginAs(USER)
    await userEvent.click(nav(/Mock Interview/))
    expect(await screen.findByLabelText(/Target my resume analysis/)).toBeDisabled()
  })
})

describe('aptitude and coding', () => {
  it('aptitude: start, answer, submit and see explanations', async () => {
    let sent
    await loginAs(USER, {
      'GET /api/aptitude/questions': () => [
        { id: 'Q01', category: 'quantitative', question: 'What is 2+2?', options: ['3', '4', '5', '6'] },
      ],
      'POST /api/aptitude/submit': (b) => {
        sent = b
        return {
          score: 1,
          total: 1,
          percent: 100,
          by_category: { quantitative: { score: 1, total: 1 } },
          details: [
            {
              id: 'Q01',
              question: 'What is 2+2?',
              options: ['3', '4', '5', '6'],
              your_answer: 1,
              correct_answer: 1,
              correct: true,
              explanation: 'Basic addition.',
            },
          ],
        }
      },
    })
    await userEvent.click(nav(/Aptitude Round/))
    await userEvent.click(screen.getByRole('button', { name: /Start Aptitude Test/ }))
    await userEvent.click(await screen.findByLabelText('4'))
    await userEvent.click(screen.getByRole('button', { name: /Submit Test/ }))
    expect((await screen.findAllByText('1 / 1')).length).toBeGreaterThan(0)
    expect(sent.answers).toEqual({ Q01: 1 })
    await userEvent.click(screen.getByRole('button', { name: /Q1: What is 2\+2\?/ }))
    expect(screen.getByText('Basic addition.')).toBeInTheDocument()
  })

  it('coding: run tests and render the per-case table; blocked code shows the error', async () => {
    let n = 0
    await loginAs(USER, {
      'GET /api/coding/problems': () => [
        {
          id: 'C01',
          title: 'Reverse a string',
          difficulty: 'easy',
          statement: 'Write reverse_string(s).',
          starter: 'def reverse_string(s):\n    pass\n',
          function: 'reverse_string',
        },
      ],
      'POST /api/coding/submit': (b) =>
        ++n === 1
          ? {
              ok: true,
              error: null,
              passed: 1,
              total: 2,
              percent: 50,
              cases: [
                { args: ['ab'], expected: 'ba', got: "'ba'", ok: true },
                { args: ['x'], expected: 'x', got: "'y'", ok: false },
              ],
            }
          : {
              ok: false,
              error: "Import of 'os' is not allowed in the coding round.",
              passed: 0,
              total: 2,
              percent: 0,
              cases: [],
            },
    })
    await userEvent.click(nav(/Coding Round/))
    expect(await screen.findByLabelText('Your solution')).toHaveValue('def reverse_string(s):\n    pass\n')
    await userEvent.click(screen.getByRole('button', { name: /Run tests/ }))
    expect(await screen.findByText('1 / 2')).toBeInTheDocument()
    expect(screen.getByText('❌ Fail')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Run tests/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent("Import of 'os' is not allowed")
  })

  it('coding: with server execution off, says it runs in the browser and keeps the editor', async () => {
    await loginAs(USER, {
      'GET /api/capabilities': () => ({ camera_check: true, voice_transcription: false, code_execution: false }),
      'GET /api/coding/problems': () => [
        {
          id: 'C01',
          title: 'Reverse a string',
          difficulty: 'easy',
          statement: 'x',
          starter: 'def reverse_string(s):\n    pass\n',
          total: 4,
          harness: '',
        },
      ],
    })
    await userEvent.click(nav(/Coding Round/))
    expect(await screen.findByText(/runs inside your browser/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Run tests/ })).toBeEnabled()
  })
})

describe('dashboard and admin', () => {
  const dash = {
    sessions: [
      {
        id: 1,
        timestamp: '2026-11-21 10:00',
        role: 'Python Developer',
        summary: {
          avg_overall_score: 60,
          avg_relevance: 55,
          avg_keyword_coverage: 50,
          avg_confidence: 70,
          avg_clarity: 80,
        },
      },
      {
        id: 2,
        timestamp: '2026-11-22 10:00',
        role: 'Python Developer',
        summary: {
          avg_overall_score: 75,
          avg_relevance: 70,
          avg_keyword_coverage: 65,
          avg_confidence: 72,
          avg_clarity: 85,
        },
      },
    ],
    aptitude: [{ id: 1, timestamp: '2026-11-23 09:00', category: 'coding', score: 4, total: 4, percent: 100 }],
    dimension_averages: { Relevance: 62.5, 'Keyword Coverage': 57.5, Confidence: 71, Clarity: 82.5 },
    missed_concepts: [
      {
        topic: 'gil',
        count: 3,
        resources: [{ title: 'Search: gil tutorial', url: 'https://www.google.com/search?q=gil' }],
      },
    ],
  }

  it('dashboard shows trends, strongest/weakest areas, missed concepts and aptitude/coding history', async () => {
    await loginAs(USER, { 'GET /api/dashboard': () => dash })
    await userEvent.click(nav(/Progress Dashboard/))
    expect(await screen.findByText(/Strongest area: Clarity/)).toBeInTheDocument()
    expect(screen.getByText(/Needs most work: Keyword Coverage/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Score trend across sessions' }).querySelectorAll('polyline')).toHaveLength(
      4,
    )
    expect(screen.getByText('Coding Assessment')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /gil tutorial/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Download full progress report/ })).toBeInTheDocument()
  })

  it('dashboard empty state', async () => {
    await loginAs(USER, {
      'GET /api/dashboard': () => ({ sessions: [], aptitude: [], dimension_averages: {}, missed_concepts: [] }),
    })
    await userEvent.click(nav(/Progress Dashboard/))
    expect(await screen.findByText(/No mock interview sessions yet/)).toBeInTheDocument()
  })

  it('admin can add a question and manage users; the API is called with the right payload', async () => {
    let added, roleChange
    await loginAs(ADMIN, {
      'GET /api/admin/stats': () => ({
        users: 3,
        sessions: 5,
        aptitude_attempts: 2,
        coding_attempts: 1,
        custom_questions: 0,
        avg_interview_score: 71.2,
        avg_aptitude_percent: 60,
        sessions_per_day: { '2026-11-21': 2 },
        sessions_per_role: {},
        database: 'SQLite',
        db_size_kb: 12.5,
      }),
      'GET /api/admin/users': () => [
        ADMIN,
        { id: 2, username: 'bob', email: '', role: 'user', created_at: '2026-11-20 09:00' },
      ],
      'GET /api/admin/questions': () => [],
      'POST /api/admin/questions': (b) => {
        added = b
        return { ok: true }
      },
      'PUT /api/admin/users/2/role': (b) => {
        roleChange = b
        return { ok: true }
      },
    })
    await userEvent.click(nav(/Admin Panel/))
    expect(await screen.findByText('71.2%')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Questions/ }))
    await userEvent.type(screen.getByLabelText('Role'), 'QA Tester')
    await userEvent.type(screen.getByLabelText('Question'), 'What is a test case?')
    await userEvent.type(screen.getByLabelText('Model answer'), 'Inputs, steps and expected results.')
    await userEvent.type(screen.getByLabelText('Keywords'), 'inputs, expected results')
    await userEvent.click(screen.getByRole('button', { name: 'Add question' }))
    await waitFor(() => expect(added).toBeDefined())
    expect(added).toMatchObject({ role: 'QA Tester', type: 'technical', keywords: ['inputs', 'expected results'] })
    await userEvent.click(screen.getByRole('button', { name: /Users/ }))
    const row = (await screen.findByText('bob')).closest('tr')
    await userEvent.click(within(row).getByRole('button', { name: 'Make admin' }))
    await waitFor(() => expect(roleChange).toEqual({ role: 'admin' }))
  })
})

describe('admin paging and audit log', () => {
  it('moves between user pages and shows recorded actions', async () => {
    const fetchSpy = () => globalThis.fetch.calls.map((c) => c.url)
    await loginAs(ADMIN, {
      'GET /api/admin/stats': () => ({
        users: 26,
        sessions: 0,
        aptitude_attempts: 0,
        coding_attempts: 0,
        custom_questions: 0,
        avg_interview_score: 0,
        avg_aptitude_percent: 0,
        sessions_per_day: {},
        sessions_per_role: {},
        database: 'SQLite',
        db_size_kb: 1,
      }),
      'GET /api/admin/users': () => ({
        items: [{ id: 3, username: 'ravi', email: '', role: 'user', created_at: 'x' }],
        total: 26,
        page: 1,
        pages: 2,
      }),
      'GET /api/admin/questions': () => ({ items: [], total: 0, page: 1, pages: 1 }),
      'GET /api/admin/audit': () => ({
        items: [{ id: 1, timestamp: 't', actor: 'boss', action: 'user.delete', target: 'old' }],
        total: 1,
        page: 1,
        pages: 1,
      }),
    })
    await userEvent.click(nav(/Admin Panel/))
    await userEvent.click(await screen.findByRole('button', { name: /Users/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }))
    await waitFor(() => expect(fetchSpy()).toContain('/api/admin/users?page=2'))
    await userEvent.click(screen.getByRole('button', { name: /Audit log/ }))
    expect(await screen.findByText('user.delete')).toBeInTheDocument()
  })
})

describe('classes page', () => {
  it('faculty sees class progress and rates an answer; students can join', async () => {
    let joined, rated
    await loginAs(
      { ...USER, role: 'faculty' },
      {
        'GET /api/classes': () => ({ owned: [{ id: 1, name: 'CSE A', code: 'AB12CD34' }], joined: [] }),
        'GET /api/review/consent': () => ({ allow: false }),
        'GET /api/review/next': () => ({
          item: { session_id: 5, idx: 0, question: 'What is a list?', answer: 'A sequence.' },
        }),
        'GET /api/review/report': () => ({
          rated_by_two: 0,
          needed: 30,
          raters_agreement: null,
          scorer_vs_humans: null,
        }),
        'GET /api/classes/1/progress': () => ({
          assignments: [{ id: 1, title: 'Week 1' }],
          students: [{ id: 2, username: 'ravi', scores: [null] }],
        }),
        'POST /api/classes/join': (b) => {
          joined = b
          return { name: 'CSE A' }
        },
        'POST /api/review/rate': (b) => {
          rated = b
          return { ok: true }
        },
      },
    )
    await userEvent.click(nav(/Classes/))
    await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    expect(await screen.findByText('ravi')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '4' }))
    await waitFor(() => expect(rated).toEqual({ session_id: 5, idx: 0, score: 4 }))
    await userEvent.type(screen.getByLabelText('Class code'), 'AB12CD34')
    await userEvent.click(screen.getByRole('button', { name: 'Join class' }))
    await waitFor(() => expect(joined).toEqual({ code: 'AB12CD34' }))
  })
})

describe('voice, resume builder and study plan', () => {
  it('each page works, and voice falls back to typing without a speech engine', async () => {
    let sent
    await loginAs(USER, {
      'GET /api/study-plan': () => [{ day: 1, date: '2026-12-30', task: 'Study gil' }],
      'POST /api/interview/start': () => ({ questions: [{ id: 'q1', question: 'What is a tuple?' }] }),
      'POST /api/voice/follow-up': () => ({ question: 'Why is it immutable?' }),
      'POST /api/interview/submit': (b) => {
        sent = b
        return {
          summary: { avg_overall_score: 50 },
          evaluations: [{ question: 'What is a tuple?', overall_score: 50, feedback: ['Add an example.'] }],
        }
      },
    })
    await userEvent.click(nav(/Study Plan/))
    expect(await screen.findByText(/Study gil/)).toBeInTheDocument()
    await userEvent.click(nav(/Resume Builder/))
    await userEvent.click(screen.getByRole('button', { name: 'Download Word' }))
    expect(await screen.findByText('Enter your name first.')).toBeInTheDocument()
    await userEvent.click(nav(/Voice Interview/))
    await screen.findByRole('option', { name: 'Python Developer' })
    await userEvent.selectOptions(screen.getByLabelText('Role'), 'Python Developer')
    await userEvent.click(screen.getByRole('button', { name: 'Start voice interview' }))
    await userEvent.type(await screen.findByLabelText('Your answer'), 'immutable')
    expect(screen.queryByRole('button', { name: 'Speak answer' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText('Why is it immutable?')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Your answer'), 'safe key')
    await userEvent.click(screen.getByRole('button', { name: 'Finish' }))
    expect(await screen.findByText('Score: 50%')).toBeInTheDocument()
    expect(sent.answers).toEqual([{ id: 'q1', answer: 'immutable safe key' }])
  })
})

describe('class CSV', () => {
  it('escapes quotes and formula-like text', async () => {
    const { progressCsv } = await import('../src/pages/Classes')
    const csv = progressCsv({ assignments: [{ title: '=1+1' }], students: [{ username: 'a"b', scores: [null] }] })
    expect(csv).toBe(`"Student","'=1+1"\r\n"a""b",""`)
  })
})

describe('code editor keys', () => {
  it('indents after a colon and on Tab', async () => {
    const { editorKey } = await import('../src/pages/Practice')
    const el = document.createElement('textarea')
    el.value = 'def f(s):'
    el.setSelectionRange(9, 9)
    let out
    editorKey({ key: 'Enter', target: el, preventDefault() {} }, (v) => {
      out = v
    })
    expect(out).toBe('def f(s):\n    ')
    editorKey({ key: 'Tab', target: el, preventDefault() {} }, (v) => {
      out = v
    })
    expect(out).toBe('def f(s):\n        ')
  })
})

describe('reset by email', () => {
  it('requests a code and sets a new password', async () => {
    let used
    mockFetch({
      'GET /api/auth/email-reset': () => ({ enabled: true }),
      'POST /api/auth/email-reset/request': () => ({ message: 'Code sent.' }),
      'POST /api/auth/email-reset/confirm': (b) => {
        used = b
        return { ok: true }
      },
    })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Forgot password?' }))
    await userEvent.type(await screen.findByLabelText('Your username or email'), 'uma')
    await userEvent.click(screen.getByRole('button', { name: 'Email me a code' }))
    expect(await screen.findByText('Code sent.')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Code from email'), 'ABCD2345')
    await userEvent.type(screen.getByLabelText('Choose a new password'), 'Newpass123')
    await userEvent.click(screen.getByRole('button', { name: 'Reset with email code' }))
    await waitFor(() => expect(used).toEqual({ identifier: 'uma', code: 'ABCD2345', new_password: 'Newpass123' }))
  })
})

describe('account page and password eye', () => {
  it('shows delete account in the menu and reveals a password on request', async () => {
    mockFetch({})
    render(<App />)
    const box = await screen.findByLabelText(/^Password/)
    expect(box).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Reveal typed text' }))
    expect(box).toHaveAttribute('type', 'text')
    await userEvent.click(screen.getByRole('button', { name: 'Hide typed text' }))
    expect(box).toHaveAttribute('type', 'password')
    cleanup()
    await loginAs(USER, {})
    await userEvent.click(nav(/My Account/))
    expect(await screen.findByRole('button', { name: /Delete my account/ })).toBeInTheDocument()
  })
})

describe('record answer without a server speech engine', () => {
  it('fills the answer from the browser speech service', async () => {
    vi.doMock('../src/audio', () => ({ startRecording: async () => ({ stop: async () => new Blob(['x']) }) }))
    vi.resetModules()
    const { VoiceRecorder } = await import('../src/components/Media')
    window.SpeechRecognition = class {
      start() {}
      stop() {
        this.onresult({ resultIndex: 0, results: [[{ transcript: 'a tuple is immutable' }]] })
        this.onend()
      }
      abort() {}
    }
    mockFetch({
      'POST /api/voice/transcribe': () => ({ text: null, error: 'Voice input is not available', speech: {} }),
    })
    let got
    render(<VoiceRecorder available={false} onResult={(r) => (got = r)} />)
    await userEvent.click(screen.getByRole('button', { name: /Record answer/ }))
    await userEvent.click(await screen.findByRole('button', { name: /Stop/ }))
    await waitFor(() => expect(got?.text).toBe('a tuple is immutable'))
    expect(screen.queryByText(/not available/)).toBeNull()
    delete window.SpeechRecognition
    vi.doUnmock('../src/audio')
  })
})

describe('helpers', () => {
  it('encodeWav writes a valid 16 kHz mono 16-bit PCM header and clamps samples', async () => {
    const blob = encodeWav(new Float32Array([0, 0.5, -0.5, 2, -2]), 16000)
    const buf = await new Promise((res) => {
      const r = new FileReader()
      r.onload = () => res(r.result)
      r.readAsArrayBuffer(blob)
    })
    const v = new DataView(buf)
    const tag = (o) => String.fromCharCode(v.getUint8(o), v.getUint8(o + 1), v.getUint8(o + 2), v.getUint8(o + 3))
    expect([tag(0), tag(8), tag(12), tag(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data'])
    expect(v.getUint16(22, true)).toBe(1)
    expect(v.getUint32(24, true)).toBe(16000)
    expect(v.getUint16(34, true)).toBe(16)
    expect(v.getUint32(40, true)).toBe(10)
    expect(v.getInt16(44 + 6, true)).toBe(32767)
    expect(v.getInt16(44 + 8, true)).toBe(-32768)
    expect(buf.byteLength).toBe(44 + 10)
  })

  it('downsample reduces 48 kHz to 16 kHz by averaging', () => {
    const out = downsample(new Float32Array(48).fill(0.5), 48000, 16000)
    expect(out).toHaveLength(16)
    expect(out[0]).toBeCloseTo(0.5)
    expect(downsample(new Float32Array(8), 8000, 16000)).toHaveLength(8)
  })

  it('LineChart draws one polyline per series and nothing for empty data', () => {
    const { container, rerender } = render(<LineChart title="t" series={{ A: [10, 50], B: [20, 90] }} />)
    expect(container.querySelectorAll('polyline')).toHaveLength(2)
    rerender(<LineChart title="t" series={{ A: [] }} />)
    expect(container.querySelector('svg')).toBeNull()
  })
})

describe('continuous integrity monitoring', () => {
  const QS = {
    role: 'Python Developer',
    targeted: 0,
    questions: [
      { id: 'py01', role: 'Python Developer', type: 'technical', difficulty: 'easy', question: 'What is a list?' },
    ],
  }
  const SUMMARY = { avg_overall_score: 70, avg_relevance: 70, avg_confidence: 70, avg_clarity: 70 }
  const EVAL = [
    {
      question: 'What is a list?',
      overall_score: 70,
      relevance_score: 70,
      keyword_coverage: 50,
      confidence_score: 70,
      clarity_score: 70,
      matched_keywords: [],
      missed_keywords: [],
      feedback: [],
    },
  ]

  function routes(onSubmit, integrity) {
    return {
      'POST /api/interview/start': () => QS,
      'POST /api/interview/submit': (b) => {
        onSubmit(b)
        return {
          session_id: 3,
          summary: { ...SUMMARY, ...(integrity ? { integrity } : {}) },
          evaluations: EVAL,
          model_answers: { py01: 'x' },
          practice_topics: [],
        }
      },
    }
  }

  it('monitoring is optional and off by default: submit reports monitored=false', async () => {
    let sent
    await loginAs(
      USER,
      routes(
        (b) => {
          sent = b
        },
        {
          monitored: false,
          score: null,
          risk: 'not_monitored',
          message: 'Integrity monitoring was not enabled for this session.',
        },
      ),
    )
    await userEvent.click(nav(/Mock Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Start New Mock Interview/ }))
    await userEvent.click(await screen.findByRole('button', { name: /Submit All Answers/ }))
    await screen.findByText(/Results/)
    expect(sent.integrity).toMatchObject({ monitored: false, events: [], frames_checked: 0 })
    expect(screen.getByText(/Integrity monitoring was not enabled/)).toBeInTheDocument()
  })

  it('camera permission denied: explains how to fix it, offers Try again, interview still works unmonitored', async () => {
    let sent
    const err = Object.assign(new Error('denied'), { name: 'NotAllowedError' })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockRejectedValue(err) },
    })
    await loginAs(
      USER,
      routes((b) => {
        sent = b
      }),
    )
    await userEvent.click(nav(/Mock Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    expect(await screen.findByText(/Camera permission was blocked/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Try again/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Start New Mock Interview/ }))
    expect(await screen.findByText(/Camera is off, so this practice runs without monitoring/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Submit All Answers/ }))
    await screen.findByText(/Results/)
    expect(sent.integrity.monitored).toBe(false)
  })

  it.each([
    ['NotFoundError', /No camera was found/],
    ['NotReadableError', /camera is busy/],
    ['Error', /Could not start the camera/],
  ])('camera error %s gets a clear message', async (name, text) => {
    const err = Object.assign(new Error('x'), { name })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockRejectedValue(err) },
    })
    await loginAs(USER, {})
    await userEvent.click(nav(/Adaptive Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    expect(await screen.findByText(text)).toBeInTheDocument()
  })

  it('camera setup: preview, position check, turn off and on again', async () => {
    const track = { stop: vi.fn(), onended: null }
    const stream = { getVideoTracks: () => [track], getTracks: () => [track] }
    const gum = vi.fn().mockResolvedValue(stream)
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: gum } })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', { configurable: true, get: () => 640 })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', { configurable: true, get: () => 480 })
    HTMLCanvasElement.prototype.getContext = () => ({ drawImage() {} })
    HTMLCanvasElement.prototype.toBlob = (cb) => cb(new Blob(['x'], { type: 'image/jpeg' }))
    const flagsByCall = [['no_face'], []]
    await loginAs(USER, {
      'POST /api/proctor/frame': () => ({ flags: flagsByCall.shift() || [], severity: 'ok', message: '', metrics: {} }),
    })
    await userEvent.click(nav(/Mock Interview/))
    expect(screen.queryByLabelText('Camera preview')).toBeNull()
    await userEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    expect(await screen.findByLabelText('Camera preview')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Check my position/ }))
    expect(await screen.findByText(/No face detected/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Check my position/ }))
    expect(await screen.findByText(/Looking good: your face is visible/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Turn off camera/ }))
    expect(track.stop).toHaveBeenCalled()
    expect(await screen.findByRole('button', { name: /Turn on camera/ })).toBeInTheDocument()
    expect(gum).toHaveBeenCalledTimes(1)
  })

  it('records tab switches and pasting, sends them with the answers and shows the integrity report', async () => {
    let sent
    const track = { stop: vi.fn(), onended: null }
    const stream = { getVideoTracks: () => [track], getTracks: () => [track] }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(stream) },
    })
    const report = {
      monitored: true,
      score: 80,
      risk: 'low',
      frames_checked: 12,
      duration_s: 61,
      flagged_frame_pct: 0,
      incident_count: 2,
      counts: {
        paste: { label: 'Pasted text into an answer', incidents: 1 },
        tab_switch: { label: 'Switched browser tab', incidents: 1 },
      },
      timeline: [{ type: 'tab_switch', label: 'Switched browser tab', start_s: 3, end_s: 3 }],
      message: 'These are automated indicators for a human reviewer, not proof of misconduct.',
    }
    await loginAs(
      USER,
      routes((b) => {
        sent = b
      }, report),
    )
    await userEvent.click(nav(/Mock Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    await screen.findByText(/Camera is ON/)
    await userEvent.click(screen.getByRole('button', { name: /Start New Mock Interview/ }))
    expect(await screen.findByText(/Integrity monitoring is ON/)).toBeInTheDocument()

    act(() => {
      document.dispatchEvent(new Event('paste'))
    })
    Object.defineProperty(document, 'hidden', { configurable: true, value: true })
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'))
    })
    Object.defineProperty(document, 'hidden', { configurable: true, value: false })
    await waitFor(() => expect(screen.getByText(/2 indicator\(s\) recorded/)).toBeInTheDocument())

    await userEvent.click(screen.getByRole('button', { name: /Submit All Answers/ }))
    const card = await screen.findByTestId('integrity-report')
    expect(within(card).getByText('80/100')).toBeInTheDocument()
    expect(within(card).getByText(/Switched browser tab: 1/)).toBeInTheDocument()
    expect(sent.integrity.monitored).toBe(true)
    expect(sent.integrity.events.map((e) => e.type)).toEqual(['paste', 'tab_switch'])
    expect(track.stop).toHaveBeenCalled()
  })

  it('a failed submit can be retried and the camera report is not lost', async () => {
    const sent = []
    const track = { stop: vi.fn(), onended: null }
    const stream = { getVideoTracks: () => [track], getTracks: () => [track] }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(stream) },
    })
    let attempts = 0
    await loginAs(USER, {
      'POST /api/interview/start': () => QS,
      'POST /api/interview/submit': (b) => {
        sent.push(b)
        attempts += 1
        if (attempts === 1) return [500, { detail: 'Something went wrong on the server. Please try again.' }]
        return { session_id: 4, summary: SUMMARY, evaluations: EVAL, model_answers: { py01: 'x' }, practice_topics: [] }
      },
    })
    await userEvent.click(nav(/Mock Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    await screen.findByText(/Camera is ON/)
    await userEvent.click(screen.getByRole('button', { name: /Start New Mock Interview/ }))
    await screen.findByText(/Integrity monitoring is ON/)
    act(() => {
      document.dispatchEvent(new Event('paste'))
    })
    await userEvent.click(screen.getByRole('button', { name: /Submit All Answers/ }))
    expect(await screen.findByText(/Something went wrong on the server/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Submit All Answers/ }))
    await screen.findByText(/Results/)
    expect(sent).toHaveLength(2)
    expect(sent[1].integrity.monitored).toBe(true)
    expect(sent[1].integrity.events.map((e) => e.type)).toEqual(['paste'])
  })
})

describe('adaptive interview, company insights, preferences and learning path', () => {
  const TYPE = {
    id: 'product',
    kind: 'type',
    name: 'Product / big-tech company',
    rounds: ['Online coding assessment', 'Problem-solving interviews'],
    looks_for: ['Problem solving and clean code'],
    tips: ['Think aloud before you write code.'],
    note: 'General patterns, not official.',
  }
  const TCS = {
    id: 'tcs',
    kind: 'company',
    name: 'TCS',
    rounds: ['NQT'],
    looks_for: ['Aptitude'],
    tips: ['Practise the NQT.'],
    sources: [{ title: 'Unstop', url: 'https://unstop.com/blog/tcs-nqt-hiring-process' }],
    note: 'Summarised from public guides, not from an official company document.',
  }
  const Q = (id, difficulty, type = 'technical') => ({
    id,
    role: 'Python Developer',
    type,
    difficulty,
    question: `Question ${id}?`,
  })
  const EVAL = {
    question: 'Question q1?',
    overall_score: 88,
    feedback: ['Good coverage.', 'Second point.', 'Third point.', 'Fourth point.'],
  }

  it('asks one question at a time, adapts the level, sends timing and shows how difficulty changed', async () => {
    const steps = []
    let submitted
    await loginAs(USER, {
      'GET /api/company-types': () => [TYPE, TCS],
      'GET /api/preferences': () => ({ feedback_detail: 'concise', pace: 'standard', pressure_seconds: 90 }),
      'POST /api/adaptive/step': (b) => {
        steps.push(b)
        if (b.answers.length === 0)
          return {
            finished: false,
            theta: 0,
            level: 'Intermediate',
            next_difficulty: 'medium',
            trail: [],
            evaluations: [],
            next_question: Q('q1', 'medium'),
            reason: 'First question: medium level, matched to your starting level.',
          }
        if (b.answers.length === 1)
          return {
            finished: false,
            theta: 0.4,
            level: 'Intermediate',
            next_difficulty: 'hard',
            trail: [{ id: 'q1', difficulty: 'medium', score: 88, theta_after: 0.4 }],
            evaluations: [EVAL],
            next_question: Q('q2', 'hard'),
            reason: 'Your last answer scored 88%, so the next question is hard.',
          }
        return {
          finished: true,
          theta: 0.8,
          level: 'Advanced',
          next_difficulty: 'hard',
          trail: [
            { id: 'q1', difficulty: 'medium', score: 88, theta_after: 0.4 },
            { id: 'q2', difficulty: 'hard', score: 90, theta_after: 0.8 },
          ],
          evaluations: [EVAL, { ...EVAL, overall_score: 90 }],
          next_question: null,
          reason: 'Interview complete.',
        }
      },
      'POST /api/interview/submit': (b) => {
        submitted = b
        return {
          session_id: 9,
          summary: { avg_overall_score: 89 },
          evaluations: [
            {
              ...EVAL,
              timing: { delay_s: 3, time_s: 40 },
              insights: {
                sentiment: { label: 'positive' },
                coherence: { label: 'well connected' },
                fillers: { total: 0 },
                star: { label: 'complete STAR structure' },
              },
              ml_quality: { label: 'strong', probability: 91 },
            },
            EVAL,
          ],
          model_answers: {},
          practice_topics: [],
        }
      },
    })
    await userEvent.click(nav(/Adaptive Interview/))
    await userEvent.selectOptions(await screen.findByLabelText(/Target company/), 'product')
    expect(screen.getByTestId('company-insights')).toHaveTextContent('Think aloud before you write code.')
    await userEvent.selectOptions(screen.getByLabelText(/Target company/), 'tcs')
    expect(screen.getByTestId('company-insights')).toHaveTextContent('Practise the NQT.')
    expect(screen.getByRole('link', { name: 'Unstop' })).toHaveAttribute(
      'href',
      'https://unstop.com/blog/tcs-nqt-hiring-process',
    )
    expect(screen.getByTestId('company-insights')).toHaveTextContent('not from an official company document')
    expect(await screen.findByText(/Pressure mode: 90s per question/)).toBeInTheDocument()
    await userEvent.clear(screen.getByLabelText(/Questions/))
    await userEvent.type(screen.getByLabelText(/Questions/), '2')
    await userEvent.click(screen.getByRole('button', { name: /Start adaptive interview/ }))
    expect(await screen.findByText(/Question q1\?/)).toBeInTheDocument()
    expect(screen.getByTestId('adaptive-status')).toHaveTextContent('Intermediate')
    expect(steps[0].company_type).toBe('tcs')

    await userEvent.type(screen.getByLabelText('Your answer'), 'A list is mutable.')
    await userEvent.click(screen.getByRole('button', { name: /Submit and get next question/ }))
    expect(await screen.findByText(/Question q2\?/)).toBeInTheDocument()
    expect(screen.getByTestId('adaptive-status')).toHaveTextContent('so the next question is hard')
    expect(steps[1].answers[0]).toMatchObject({ id: 'q1', answer: 'A list is mutable.' })
    expect(typeof steps[1].answers[0].delay_s).toBe('number')
    expect(typeof steps[1].answers[0].time_s).toBe('number')

    await userEvent.type(screen.getByLabelText('Your answer'), 'Decorators wrap functions.')
    await userEvent.click(screen.getByRole('button', { name: /Submit last answer/ }))
    expect(await screen.findByTestId('adaptive-trail')).toHaveTextContent('Q2: hard')
    expect(submitted.answers).toHaveLength(2)
    expect(submitted.integrity.monitored).toBe(false)
    expect(screen.getByText(/STAR: complete STAR structure/)).toBeInTheDocument()
    expect(screen.getByText(/ML quality estimate: strong \(91%\)/)).toBeInTheDocument()
    expect(screen.queryByText('Fourth point.')).not.toBeInTheDocument() // concise feedback shows the top 3 points
    expect(screen.getAllByText('Third point.').length).toBeGreaterThan(0)
  })

  it('shows the learning path and saves preferences on the dashboard', async () => {
    let saved
    await loginAs(USER, {
      'GET /api/preferences': () => ({ feedback_detail: 'detailed', pace: 'standard', pressure_seconds: 120 }),
      'PUT /api/preferences': (b) => {
        saved = b
        return b
      },
      'GET /api/dashboard': () => ({
        sessions: [],
        aptitude: [],
        coding: [],
        dimension_averages: {},
        recurring_weak: [],
        resources: {},
        learning_path: {
          has_data: true,
          level: 'Intermediate',
          ability: 0.2,
          trend: 'improving',
          recommended_difficulty: 'hard',
          weakest_dimension: 'Clarity',
          sessions: 3,
          next_steps: ['Focus on clarity (your lowest average, 61%).'],
        },
      }),
    })
    await userEvent.click(nav(/Progress Dashboard/))
    const card = await screen.findByTestId('learning-path')
    expect(card).toHaveTextContent('improving')
    expect(card).toHaveTextContent('Focus on clarity')
    const prefs = await screen.findByTestId('preferences-card')
    await userEvent.selectOptions(within(prefs).getByLabelText(/Learning pace/), 'fast')
    await userEvent.selectOptions(within(prefs).getByLabelText(/Feedback detail/), 'concise')
    await userEvent.click(within(prefs).getByRole('button', { name: /Save preferences/ }))
    expect(await screen.findByText('Preferences saved.')).toBeInTheDocument()
    expect(saved).toEqual({ feedback_detail: 'concise', pace: 'fast', pressure_seconds: 120 })
  })

  it('shows the body language report after an interview with camera samples', async () => {
    const track = { stop: vi.fn(), onended: null }
    const stream = { getVideoTracks: () => [track], getTracks: () => [track] }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(stream) },
    })
    const report = {
      available: true,
      samples: 12,
      non_verbal_score: 82,
      eye_contact_pct: 90,
      head_turned_pct: 0,
      out_of_view_pct: 0,
      posture_score: 80,
      posture_label: 'steady',
      movement_score: 75,
      movement_label: 'calm',
      smile_pct: 20,
      tips: ['Good screen contact.'],
      note: 'Measured with simple OpenCV face detectors.',
    }
    await loginAs(USER, {
      'POST /api/interview/start': () => ({
        role: 'Python Developer',
        targeted: 0,
        questions: [
          { id: 'py01', role: 'Python Developer', type: 'technical', difficulty: 'easy', question: 'What is a list?' },
        ],
      }),
      'POST /api/interview/submit': () => ({
        session_id: 5,
        summary: {
          avg_overall_score: 70,
          avg_relevance: 70,
          avg_confidence: 70,
          avg_clarity: 70,
          body_language: report,
        },
        evaluations: [
          {
            question: 'What is a list?',
            overall_score: 70,
            relevance_score: 70,
            keyword_coverage: 50,
            confidence_score: 70,
            clarity_score: 70,
            matched_keywords: [],
            missed_keywords: [],
            feedback: [],
          },
        ],
        model_answers: { py01: 'x' },
        practice_topics: [],
      }),
    })
    await userEvent.click(nav(/Mock Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    await screen.findByText(/Camera is ON/)
    await userEvent.click(screen.getByRole('button', { name: /Start New Mock Interview/ }))
    await screen.findByText(/Integrity monitoring is ON/)
    await userEvent.click(screen.getByRole('button', { name: /Submit All Answers/ }))
    const card = await screen.findByTestId('body-language-report')
    expect(card).toHaveTextContent('82/100')
    expect(card).toHaveTextContent('Good screen contact.')
  })
})

describe('home page, roles and login', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('home shows a short start-here guide and feature cards that open pages', async () => {
    await loginAs(USER, { 'GET /api/aptitude/categories': () => [] })
    expect(screen.getByRole('heading', { name: /Start here in 3 steps/ })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /^Open (?!menu)/ })).toHaveLength(9)
    await userEvent.click(screen.getByRole('button', { name: 'Open Resume Analyzer' }))
    expect(await screen.findByRole('heading', { name: /Resume Analyzer/ })).toBeInTheDocument()
  })

  it('sidebar is grouped into Prepare, Interview and Progress', async () => {
    await loginAs(USER)
    const navEl = screen.getByRole('navigation', { name: 'Main' })
    for (const g of ['Prepare', 'Interview', 'Progress'])
      expect(within(navEl).getByRole('group', { name: g })).toBeInTheDocument()
    expect(within(navEl).queryByRole('group', { name: 'Admin' })).toBeNull()
  })

  it('resume analyzer groups roles by domain, searches them and starts a mock interview for the chosen role', async () => {
    await loginAs(USER)
    await userEvent.click(nav(/Resume Analyzer/))
    const select = await screen.findByLabelText('Job role template')
    expect(within(select).getByRole('group', { name: 'AI & Machine Learning' })).toBeInTheDocument()
    expect(within(select).getByRole('group', { name: 'Cloud & DevOps' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Search job roles'), 'cloud')
    expect(within(select).queryByRole('option', { name: 'ML Engineer' })).toBeNull()
    await userEvent.selectOptions(select, 'Cloud Engineer')
    expect(screen.getByPlaceholderText(/Paste the job description/)).toHaveValue('Need aws and terraform')
    await userEvent.click(screen.getByRole('button', { name: /Practice a mock interview for Cloud Engineer/ }))
    expect(await screen.findByLabelText('Target role')).toHaveValue('Cloud Engineer')
  })

  it('email is required when registering and login says username or email', async () => {
    let sent
    mockFetch({
      'POST /api/auth/register': (b) => {
        sent = b
        return { token: 't', user: USER }
      },
    })
    render(<App />)
    expect(await screen.findByLabelText(/Username or email/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Register' }))
    const email = screen.getByLabelText(/^Email/)
    expect(email).toBeRequired()
    await userEvent.type(email, 'new@example.com')
    await userEvent.type(screen.getByLabelText(/^Username/), 'newuser')
    await userEvent.type(screen.getByLabelText(/^Password/), 'Goodpass1')
    await userEvent.type(screen.getByLabelText(/Confirm password/), 'Goodpass1')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    await waitFor(() => expect(sent).toBeTruthy())
    expect(sent.email).toBe('new@example.com')
  })
})

describe('recovery, revision, simulation, readiness, admin and mobile menu', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('registering shows a one-time recovery code that must be confirmed before the app opens', async () => {
    mockFetch({ 'POST /api/auth/register': () => ({ token: 't', user: USER, recovery_code: 'ABCD-EFGH-JKMN' }) })
    render(<App />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Register' }))
    await userEvent.type(screen.getByLabelText(/^Username/), 'newuser')
    await userEvent.type(screen.getByLabelText(/^Email/), 'new@example.com')
    await userEvent.type(screen.getByLabelText(/^Password/), 'Goodpass1')
    await userEvent.type(screen.getByLabelText(/Confirm password/), 'Goodpass1')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByTestId('recovery-code')).toHaveTextContent('ABCD-EFGH-JKMN')
    const go = screen.getByRole('button', { name: 'Continue to the app' })
    expect(go).toBeDisabled()
    await userEvent.click(screen.getByLabelText(/I have saved my recovery code/))
    expect(go).toBeEnabled()
  })

  it('forgot password: reset with the recovery code and receive a new one', async () => {
    let sent
    mockFetch({
      'POST /api/auth/reset': (b) => {
        sent = b
        return { ok: true, recovery_code: 'NEW1-NEW2-NEW3' }
      },
    })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Forgot password?' }))
    await userEvent.type(screen.getByLabelText(/^Username/), 'ravi')
    await userEvent.type(screen.getByLabelText(/Recovery code/), 'abcd-efgh-jkmn')
    await userEvent.type(screen.getByLabelText(/New password/), 'Newpass22')
    await userEvent.click(screen.getByRole('button', { name: 'Reset password' }))
    expect(await screen.findByTestId('recovery-code')).toHaveTextContent('NEW1-NEW2-NEW3')
    expect(sent).toEqual({ username: 'ravi', recovery_code: 'abcd-efgh-jkmn', new_password: 'Newpass22' })
  })

  it('revision: shows due questions, scores an answer and reports when it is next due', async () => {
    let sent
    await loginAs(USER, {
      'GET /api/revision': () => ({
        counts: { due: 1, total: 3 },
        items: [
          {
            id: 'py01',
            type: 'technical',
            difficulty: 'easy',
            question: 'What is a list?',
            last_score: 40,
            reps: 0,
            role: 'Python Developer',
          },
        ],
      }),
      'POST /api/revision/answer': (b) => {
        sent = b
        return {
          evaluation: { overall_score: 82, feedback: ['Good.'] },
          model_answer: 'A list is mutable.',
          revision: { status: 'scheduled', next_in_days: 3 },
        }
      },
    })
    await userEvent.click(nav(/Revision/))
    expect(await screen.findByText('What is a list?', { exact: false })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Your answer to py01'), 'A mutable ordered collection')
    await userEvent.click(screen.getByRole('button', { name: 'Check my answer' }))
    expect(await screen.findByText(/Next review in 3 days/)).toBeInTheDocument()
    expect(screen.getByText(/A list is mutable/)).toBeInTheDocument()
    expect(sent).toEqual({ id: 'py01', answer: 'A mutable ordered collection' })
  })

  it('revision: explains an empty list', async () => {
    await loginAs(USER, { 'GET /api/revision': () => ({ counts: { due: 0, total: 0 }, items: [] }) })
    await userEvent.click(nav(/Revision/))
    expect(await screen.findByTestId('revision-empty')).toHaveTextContent('added here automatically')
  })

  it('simulation: three rounds, a skipped round is not counted as zero, readiness is shown', async () => {
    let saved
    await loginAs(USER, {
      'GET /api/aptitude/questions': () => [
        { id: 'q1', category: 'quantitative', question: 'What is 2+2?', options: ['3', '4'] },
      ],
      'POST /api/aptitude/submit': () => ({ score: 1, total: 1, percent: 100, by_category: {}, details: [] }),
      'POST /api/interview/start': (b) => ({
        role: b.role,
        questions: [
          {
            id: b.category === 'technical' ? 't1' : 'h1',
            type: b.category,
            difficulty: 'easy',
            question: 'Explain ' + b.category,
          },
        ],
      }),
      'POST /api/interview/submit': () => ({
        session_id: 1,
        summary: { avg_overall_score: 70 },
        evaluations: [],
        model_answers: {},
        practice_topics: [],
      }),
      'POST /api/simulation/save': (b) => {
        saved = b
        return {
          score: 85,
          rounds: [
            { name: 'Aptitude', value: 100, weight: 25 },
            { name: 'Technical interview', value: 70, weight: 45 },
          ],
          skipped: ['HR interview'],
          readiness: {
            score: 61,
            level: 'Almost there',
            components: [],
            next_actions: ['Upload your resume in the Resume Analyzer and fix the top items.'],
            coverage: 80,
          },
        }
      },
    })
    await userEvent.click(nav(/Placement Simulation/))
    await userEvent.click(await screen.findByRole('button', { name: /Start the simulation/ }))
    await userEvent.click(await screen.findByLabelText('4'))
    await userEvent.click(screen.getByRole('button', { name: 'Submit this round' }))
    await userEvent.type(await screen.findByLabelText('Round 2 of 3: Technical interview answer 1'), 'my answer')
    await userEvent.click(screen.getByRole('button', { name: 'Submit this round' }))
    await screen.findByText(/Round 3 of 3: HR interview/)
    await userEvent.click(screen.getByRole('button', { name: 'Skip this round' }))
    expect(await screen.findByTestId('simulation-result')).toHaveTextContent('Simulation score: 85/100')
    expect(screen.getByTestId('simulation-result')).toHaveTextContent('Skipped: HR interview (not counted)')
    expect(saved).toEqual({ aptitude_pct: 100, technical_score: 70, hr_score: null })
  })

  it('dashboard shows the readiness score and can create a new recovery code', async () => {
    await loginAs(USER, {
      'GET /api/dashboard': () => ({ sessions: [], aptitude: [], dimension_averages: {}, missed_concepts: [] }),
      'GET /api/readiness': () => ({
        score: 64,
        level: 'Almost there',
        coverage: 80,
        next_actions: ['Take an aptitude test.'],
        components: [
          { name: 'Interview practice', value: 70.2, weight: 35, tip: null },
          { name: 'Coding', value: null, weight: 15, tip: 'Solve a few problems.' },
        ],
      }),
      'POST /api/me/recovery-code': () => ({ recovery_code: 'ZZZZ-YYYY-XXXX' }),
    })
    await userEvent.click(nav(/Progress Dashboard/))
    const card = await screen.findByTestId('readiness')
    expect(card).toHaveTextContent('Placement readiness: 64/100')
    expect(card).toHaveTextContent('not tried')
    await userEvent.click(screen.getByText(/My account & data/))
    await userEvent.type(screen.getByLabelText('Your password'), 'Goodpass1')
    await userEvent.click(screen.getByRole('button', { name: 'Show a new recovery code' }))
    expect(await screen.findByTestId('new-recovery-code')).toHaveTextContent('ZZZZ-YYYY-XXXX')
  })

  it('resume: progress since last time, bullet coach and the PDF report', async () => {
    const analysis = {
      resume_score: { score: 74, grade: 'Good', summary: 's', top_fixes: [], categories: [] },
      target: null,
      result: null,
      suggested_roles: [],
      resume_skills: ['python'],
      skills_by_category: {},
      profile: { degrees: [], cgpa: null, organizations: [], locations: [], years: [], engine: 'regex' },
      resources: {},
      level: 'fresher',
      level_reason: 'x',
      bullet_tips: [
        {
          line: 'Responsible for the college website.',
          issues: ['Starts with a weak phrase: say what you actually did.'],
          example: 'Built the college website, resulting in <add a real number>.',
        },
      ],
      history: { id: 5, previous_score: 62, delta: 12, count: 2 },
    }
    await loginAs(USER, {
      'POST /api/resume/analyze': () => analysis,
      'GET /api/resume/history': () => [
        { id: 4, score: 62, timestamp: 'a' },
        { id: 5, score: 74, timestamp: 'b' },
      ],
    })
    await userEvent.click(nav(/Resume Analyzer/))
    await userEvent.upload(
      await screen.findByLabelText('Resume file'),
      new File(['x'], 'r.txt', { type: 'text/plain' }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    expect(await screen.findByTestId('resume-progress')).toHaveTextContent('+12 since your last analysis (62 → 74)')
    expect(screen.getByTestId('bullet-tips')).toHaveTextContent('Responsible for the college website.')
    expect(screen.getByRole('button', { name: /Download PDF report/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /AI coach/ })).toBeNull()
  })

  it('admin: analytics tab, temporary password and CSV import', async () => {
    let imported
    await loginAs(ADMIN, {
      'GET /api/admin/stats': () => ({
        users: 1,
        sessions: 0,
        aptitude_attempts: 0,
        coding_attempts: 0,
        custom_questions: 0,
        avg_interview_score: 0,
        avg_aptitude_percent: 0,
        sessions_per_day: {},
        sessions_per_role: {},
        database: 'SQLite',
        db_size_kb: 1,
      }),
      'GET /api/admin/users': () => [{ id: 3, username: 'ravi', email: '', role: 'user', created_at: 'x' }],
      'GET /api/admin/questions': () => [],
      'GET /api/admin/analytics': () => ({
        roles: [{ role: 'Python Developer', attempts: 4, avg_score: 66.5, best: 90, worst: 40 }],
        hardest_questions: [{ role: 'Python Developer', question: 'What is a GIL?', attempts: 3, avg_score: 31 }],
      }),
      'PUT /api/admin/users/3/password': () => ({ username: 'ravi', temporary_password: 'Abc123xyz9' }),
      'POST /api/admin/questions/import': (b) => {
        imported = b
        return { added: 2, errors: ['Row 4: bad'] }
      },
    })
    window.confirm = () => true
    await userEvent.click(nav(/Admin Panel/))
    await userEvent.click(await screen.findByRole('button', { name: /Analytics/ }))
    expect(await screen.findByText('What is a GIL?')).toBeInTheDocument()
    expect(screen.getByText('66.5%')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Users/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Reset password' }))
    expect(await screen.findByText(/Abc123xyz9/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Questions/ }))
    await userEvent.upload(await screen.findByLabelText('CSV file'), new File(['a,b'], 'q.csv', { type: 'text/csv' }))
    expect(await screen.findByText(/Imported 2 question\(s\)\. Skipped: Row 4: bad/)).toBeInTheDocument()
    expect(imported).toBeTruthy()
  })

  it('hints can be switched to Telugu and the choice is remembered', async () => {
    await loginAs(USER)
    expect(screen.getByTestId('hint')).toHaveTextContent('Start with your resume')
    await userEvent.click(screen.getByRole('button', { name: 'Switch hint language' }))
    expect(screen.getByTestId('hint')).toHaveTextContent('రెజ్యూమె')
    expect(localStorage.getItem('iai_lang')).toBe('te')
  })

  it('the menu button opens and closes the navigation (phones)', async () => {
    await loginAs(USER)
    const btn = screen.getByRole('button', { name: 'Open menu' })
    expect(btn).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(btn)
    expect(btn).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('navigation', { name: 'Main' })).toHaveClass('open')
    await userEvent.click(nav(/Aptitude Round/))
    expect(screen.getByRole('navigation', { name: 'Main' })).not.toHaveClass('open')
  })
})

describe('timed test, faculty view, ATS preview, follow-ups', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  const QUESTIONS = [
    { id: 'a1', category: 'quantitative', question: 'What is 2+2?', options: ['3', '4', '5'] },
    { id: 'a2', category: 'logical', question: 'Next in 1,2,3?', options: ['4', '5', '6'] },
  ]
  const GRADED = {
    score: 1,
    total: 2,
    percent: 50,
    by_category: { quantitative: { score: 1, total: 1 }, logical: { score: 0, total: 1 } },
    details: [
      {
        id: 'a1',
        category: 'quantitative',
        question: 'What is 2+2?',
        options: ['3', '4', '5'],
        your_answer: 1,
        correct_answer: 1,
        correct: true,
        explanation: 'Basic sum.',
      },
      {
        id: 'a2',
        category: 'logical',
        question: 'Next in 1,2,3?',
        options: ['4', '5', '6'],
        your_answer: 1,
        correct_answer: 0,
        correct: false,
        explanation: 'Add one.',
      },
    ],
  }

  it('timed test: palette, marking, manual submit with negative marking and review', async () => {
    let sent
    await loginAs(USER, {
      'GET /api/aptitude/questions': () => QUESTIONS,
      'POST /api/aptitude/submit': (b) => {
        sent = b
        return GRADED
      },
    })
    await userEvent.click(nav(/Timed Test/))
    await userEvent.selectOptions(await screen.findByLabelText('Test format'), 'wipro')
    expect(screen.getByText(/official patterns/, { exact: false })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Start the timed test/ }))
    expect(await screen.findByTestId('timer')).toHaveTextContent('25:00')
    await userEvent.click(screen.getByLabelText('4'))
    await userEvent.click(screen.getByRole('button', { name: /Mark for review/ }))
    expect(screen.getByRole('button', { name: /Go to question 1, answered, marked/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Next/ }))
    await userEvent.click(screen.getByLabelText('5'))
    window.confirm = () => true
    await userEvent.click(screen.getByRole('button', { name: 'Submit test' }))
    const res = await screen.findByTestId('timed-result')
    expect(res).toHaveTextContent('Result: 0.75 / 2 marks') // 1 correct - 0.25 for 1 wrong
    expect(res).toHaveTextContent('Wrong')
    expect(sent.answers).toEqual({ a1: 1, a2: 1 })
    await userEvent.click(screen.getByText(/Q2\. Next in 1,2,3\?/))
    expect(screen.getByText(/Correct answer: 4/)).toBeInTheDocument()
  })

  it('timed test submits by itself when the time is over', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let sent
    try {
      await loginAs(USER, {
        'GET /api/aptitude/questions': () => QUESTIONS,
        'POST /api/aptitude/submit': (b) => {
          sent = b
          return GRADED
        },
      })
      await userEvent.click(nav(/Timed Test/))
      await userEvent.selectOptions(await screen.findByLabelText('Test format'), 'custom')
      await userEvent.click(screen.getByRole('button', { name: /Start the timed test/ }))
      await screen.findByTestId('timer')
      await userEvent.click(screen.getByLabelText('4'))
      await act(async () => {
        vi.advanceTimersByTime(20 * 60 * 1000 + 2000)
      })
      expect(await screen.findByText(/Time ended, so your answers were submitted automatically/)).toBeInTheDocument()
      expect(sent.answers).toEqual({ a1: 1, a2: null })
    } finally {
      vi.useRealTimers()
    }
  })

  it('faculty view shows progress numbers, filters and sorts; students cannot see it', async () => {
    const batch = {
      students: [
        {
          username: 'ravi',
          interviews: 3,
          avg_interview: 70.5,
          aptitude_tests: 2,
          resume_score: 80,
          readiness: 72,
          level: 'Almost there',
          last_active: '2026-12-20 10:00',
          inactive: false,
        },
        {
          username: 'sita',
          interviews: 0,
          avg_interview: null,
          aptitude_tests: 0,
          resume_score: null,
          readiness: null,
          level: 'Not started',
          last_active: null,
          inactive: true,
        },
      ],
      summary: {
        total: 2,
        inactive: 1,
        avg_readiness: 72,
        distribution: { '0-39': 0, '40-59': 0, '60-79': 1, '80-100': 0 },
        needs_attention: ['sita'],
      },
    }
    await loginAs({ ...USER, role: 'faculty' }, { 'GET /api/faculty/batch': () => batch })
    expect(screen.getByRole('navigation', { name: 'Main' })).toHaveTextContent('Faculty view')
    expect(
      within(screen.getByRole('navigation', { name: 'Main' })).queryByRole('button', { name: /Admin Panel/ }),
    ).toBeNull()
    await userEvent.click(nav(/Faculty view/))
    expect((await screen.findByText('Needs attention:', { exact: false })).closest('p')).toHaveTextContent('sita')
    expect(screen.getByText(/^never/, { selector: 'td' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Search students'), 'rav')
    expect(screen.queryByText('sita', { selector: 'td' })).toBeNull()
    expect(screen.getByRole('button', { name: /Download CSV/ })).toBeInTheDocument()
  })

  it('students do not get the faculty menu', async () => {
    await loginAs(USER)
    expect(screen.getByRole('navigation', { name: 'Main' })).not.toHaveTextContent('Faculty view')
  })

  it('resume: ATS preview lists warnings and highlights job skills in the extracted text', async () => {
    const analysis = {
      resume_score: { score: 70, grade: 'Good', summary: 's', top_fixes: [], categories: [] },
      target: { source: 'job role', label: 'Python Developer' },
      result: {
        final_score: 60,
        skill_overlap_score: 60,
        tfidf_score: 5,
        text_match_score: 25,
        matched_skills: ['python'],
        missing_skills: ['docker'],
        extra_skills: [],
        warning: null,
        soft_skills_in_job: [],
        soft_skills_in_resume: [],
      },
      suggested_roles: [],
      resume_skills: ['python'],
      skills_by_category: {},
      profile: { degrees: [], cgpa: null, organizations: [], locations: [], years: [], engine: 'regex' },
      resources: {},
      level: 'fresher',
      level_reason: 'x',
      bullet_tips: [],
      history: { id: 1, previous_score: null, delta: null, count: 1 },
      ats_preview: {
        sections: ['education', 'skills'],
        contact: { email: true, phone: false, linkedin: false, github: true },
        characters: 300,
        lines: 12,
        skills: ['python'],
        warnings: ['Many lines have big gaps inside them. This usually means a two-column layout.'],
        excerpt: 'JANE DOE\nSkills: Python, Docker\nBuilt apps with Python',
      },
    }
    await loginAs(USER, { 'POST /api/resume/analyze': () => analysis })
    await userEvent.click(nav(/Resume Analyzer/))
    await userEvent.upload(
      await screen.findByLabelText('Resume file'),
      new File(['x'], 'r.txt', { type: 'text/plain' }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Analyze Resume' }))
    const ats = await screen.findByTestId('ats-preview')
    expect(ats).toHaveTextContent('two-column layout')
    expect(ats).toHaveTextContent('Phone ❌')
    await userEvent.click(within(ats).getByText(/Show the extracted text/))
    const marks = ats.querySelectorAll('mark')
    expect([...marks].map((m) => m.textContent.toLowerCase())).toEqual(['python', 'docker', 'python'])
    expect(ats.querySelector('mark.miss').textContent).toBe('Docker')
    expect(ats.querySelectorAll('mark.hit')).toHaveLength(2)
  })

  it('mock interview results suggest follow-up questions for missed concepts', async () => {
    await loginAs(USER, {
      'POST /api/interview/start': () => ({
        role: 'Python Developer',
        questions: [{ id: 'p1', type: 'technical', difficulty: 'easy', question: 'What is a list?' }],
      }),
      'POST /api/interview/submit': () => ({
        session_id: 1,
        summary: {
          avg_overall_score: 40,
          answered: 1,
          strongest_question: 'q',
          strongest_score: 40,
          weakest_question: 'q',
          weakest_score: 40,
          dimension_averages: {},
        },
        evaluations: [
          {
            question: 'What is a list?',
            overall_score: 40,
            relevance_score: 40,
            keyword_coverage: 20,
            confidence_score: 50,
            clarity_score: 50,
            matched_keywords: ['list'],
            missed_keywords: ['mutable', 'index', 'slice'],
            feedback: [],
          },
        ],
        model_answers: { p1: 'A list is mutable.' },
        practice_topics: [],
      }),
    })
    await userEvent.click(nav(/Mock Interview/))
    await userEvent.click(await screen.findByRole('button', { name: /Start New Mock Interview/ }))
    await userEvent.click(await screen.findByRole('button', { name: /Submit All Answers/ }))
    await userEvent.click(await screen.findByText(/Q1: What is a list/))
    const fu = await screen.findByTestId('follow-ups')
    expect(fu).toHaveTextContent('You did not mention “mutable”')
    expect(fu).toHaveTextContent('You did not mention “index”')
    expect(fu).not.toHaveTextContent('slice')
  })
})

describe('safety net', () => {
  it('a crashing screen shows a friendly message instead of a white page', async () => {
    const Boom = () => {
      throw new Error('kaboom detail')
    }
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    )
    expect(screen.getByTestId('error-boundary')).toHaveTextContent('Something went wrong on this screen')
    expect(screen.getByTestId('error-boundary')).toHaveTextContent('kaboom detail')
    expect(screen.getByRole('button', { name: 'Reload the page' })).toBeInTheDocument()
    spy.mockRestore()
  })
})
