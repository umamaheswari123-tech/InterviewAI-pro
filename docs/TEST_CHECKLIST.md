# Test checklist before deploying

Automatic first: `test.bat` (or `python backend/tests/run_all.py`) must end with ALL TEST FILES PASSED.
Then open the deployed site and tick these. Each line says what you should see.

## A. Empty and wrong input
- [ ] Resume page: click Analyze with nothing uploaded -> warning, no error page.
- [ ] Upload an empty .txt file -> "The file is empty" message.
- [ ] Rename a .jpg or .exe to .pdf and upload -> "could not be read" message.
- [ ] Upload a scanned PDF (photo of a resume) -> message asking for a text-based PDF.
- [ ] Upload a file bigger than 6 MB -> refused with a message.
- [ ] Paste only symbols (`!!!`) as job description -> score 0, no crash.
- [ ] Mock interview: submit with every answer empty -> scores 0 with feedback.
- [ ] Type 10,000 characters in an answer -> still works.

## B. Camera and microphone
- [ ] Block the camera permission in the browser, start an interview with monitoring on -> warning, interview continues unmonitored.
- [ ] Unplug or disable the webcam -> same.
- [ ] Allow the camera, cover the lens -> "No face detected" appears within about 10 seconds.
- [ ] Bring a second person into view -> "More than one face".
- [ ] Switch to another browser tab and back -> counted in the integrity report.
- [ ] Microphone blocked or speech engine missing -> message, typing still works.
- [ ] Open the site on your phone over https and repeat the camera test.

## C. Bad PDF and reports
- [ ] Download the session PDF after an interview with Telugu text in an answer -> opens.
- [ ] Download the progress PDF for a new user with no sessions -> opens.

## D. Two users at the same time
- [ ] Open two different browsers (or one normal and one incognito), register two users.
- [ ] Both start an interview and submit within the same minute.
- [ ] Each dashboard shows only that user's sessions.
- [ ] Admin panel shows both users, and no "database is locked" message appears.

## E. Refresh and double clicks
- [ ] Press F5 in the middle of an interview (Streamlit: you log in again; React: still logged in, interview restarts) -> no error page.
- [ ] Click Submit twice quickly -> one session in the dashboard, not two.
- [ ] Press the browser Back button after submitting -> no error page.
- [ ] Wrong password 5 times -> lockout message, correct password works after the lock ends.

## F. Deployment
- [ ] `https://<your-site>/api/health` shows `{"status":"ok"}` (React app).
- [ ] Redeploy once, log in again: your data is still there (means PostgreSQL is connected).
- [ ] The Actions tab shows green ticks for Windows and Linux.
- [ ] Open the site once 5 minutes before the review (free hosting sleeps).
