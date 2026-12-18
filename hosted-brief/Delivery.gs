// Runs under the Drive owner's Google Apps Script account.
const REPOSITORY = 'SameedIrfan7/daily-video-brief';
const FOLDER_ID = '1ndFBE1PhJ0uOY5pgnaDiXJ7dxXRiSaLL';
const IST = 'Asia/Kolkata';

function installDailyDelivery() {
  const settings = PropertiesService.getScriptProperties();
  if (!settings.getProperty('GITHUB_ACTIONS_READ_TOKEN')) {
    throw new Error('Set the private repository Actions read token in Script Properties before installing.');
  }
  const recipient = Session.getEffectiveUser().getEmail();
  if (!recipient) throw new Error('Run setup while signed in as the Drive owner.');
  DriveApp.getFolderById(FOLDER_ID).getName();
  MailApp.getRemainingDailyQuota();
  if (!ScriptApp.getProjectTriggers().some(trigger => trigger.getHandlerFunction() === 'deliverToday')) {
    ScriptApp.newTrigger('deliverToday').timeBased().everyMinutes(15).create();
  }
}

function getRepositoryResource(path, token) {
  if (!path.startsWith('/repos/' + REPOSITORY + '/actions/')) throw new Error('Unexpected artifact path.');
  return UrlFetchApp.fetch('https://api.github.com' + path, {
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
    followRedirects: false
  });
}

function deliverToday() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const today = Utilities.formatDate(new Date(), IST, 'yyyy-MM-dd');
    const time = Utilities.formatDate(new Date(), IST, 'HHmm');
    const settings = PropertiesService.getScriptProperties();
    if (time < '1645' || settings.getProperty('DELIVERED_DATE') === today) return;
    const token = settings.getProperty('GITHUB_ACTIONS_READ_TOKEN');
    const recipient = Session.getEffectiveUser().getEmail();
    if (!token || !recipient) throw new Error('Delivery permissions are incomplete.');
    const actions = '/repos/' + REPOSITORY + '/actions';
    const runs = JSON.parse(getRepositoryResource(actions + '/workflows/daily.yml/runs?status=success&per_page=10',
                                                token).getContentText()).workflow_runs;
    for (const run of runs) {
      if (Utilities.formatDate(new Date(run.created_at), IST, 'yyyy-MM-dd') !== today) continue;
      const listing = getRepositoryResource(actions + '/runs/' + run.id + '/artifacts', token);
      const artifact = JSON.parse(listing.getContentText()).artifacts.find(item =>
        item.name === 'daily-video-brief' && !item.expired && Number.isSafeInteger(item.id) && item.size_in_bytes < 35_000_000);
      if (!artifact) continue;
      const redirect = getRepositoryResource(actions + '/artifacts/' + artifact.id + '/zip', token);
      const headers = redirect.getAllHeaders();
      const link = headers.Location || headers.location;
      if (redirect.getResponseCode() !== 302 || typeof link !== 'string' || !link.startsWith('https://')) {
        throw new Error('GitHub did not return a secure artifact download link.');
      }
      const blobs = Utilities.unzip(UrlFetchApp.fetch(link).getBlob());
      const expected = 'daily-brief-' + today;
      const deliverables = ['.mp4', '.srt', '.json'].map(ext =>
        blobs.find(blob => blob.getName() === expected + ext));
      if (deliverables.some(blob => !blob)) continue;
      const metadata = JSON.parse(deliverables[2].getDataAsString());
      if (metadata.fixture !== false || metadata.date !== today) continue;
      const parent = DriveApp.getFolderById(FOLDER_ID);
      const existing = parent.getFoldersByName(today);
      const dated = existing.hasNext() ? existing.next() : parent.createFolder(today);
      const files = deliverables.map((blob, index) => {
        const matches = dated.getFilesByName(blob.getName());
        const expectedType = ['video/mp4', 'application/x-subrip', 'application/json'][index];
        return matches.hasNext() ? matches.next() : dated.createFile(blob.setContentType(expectedType));
      });
      if (MailApp.getRemainingDailyQuota() < 1) throw new Error('The delivery account has no mail quota left today.');
      MailApp.sendEmail(recipient, 'Your daily video brief — ' + today,
                        'Watch the finished video: ' + files[0].getUrl() +
                        '\n\nCaptions and sources: ' + dated.getUrl());
      settings.setProperty('DELIVERED_DATE', today);
      return;
    }
  } finally {
    lock.releaseLock();
  }
}
