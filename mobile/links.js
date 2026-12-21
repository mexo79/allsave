// Shared between the Expo app and the local UI. No clipboard/network access.
const hosts = {
  Instagram: ['instagram.com','www.instagram.com','m.instagram.com'],
  TikTok: ['tiktok.com','www.tiktok.com','m.tiktok.com','vm.tiktok.com','vt.tiktok.com'],
  'X / Twitter': ['x.com','www.x.com','twitter.com','www.twitter.com','mobile.twitter.com'],
  Facebook: ['facebook.com','www.facebook.com','m.facebook.com','web.facebook.com','fb.watch','fb.com','www.fb.com'],
};
const credits = {Instagram:'instagram',TikTok:'tiktok','X / Twitter':'twitter',Facebook:'facebook'};

function detect(raw) {
  if (typeof raw !== 'string') return null;
  const value = raw.trim();
  if ((value.match(/:\/\//g)||[]).length>1 || !value || value.length > 2048 || /[\s\\\x00-\x1f\x7f]/.test(value)) return null;
  const address = value.includes('://') ? value : 'https://' + value;
  // Check the raw authority before URL normalizes explicit ports and dot segments.
  if (!/^https:\/\/[a-z0-9.-]+\//i.test(address) || /\/(?:\.|%2e){1,2}(?:\/|[?#]|$)/i.test(address)) return null;
  try {
    const u = new URL(address);
    const platform = Object.keys(hosts).find(p => hosts[p].includes(u.hostname));
    if (!platform || u.protocol !== 'https:' || u.username || u.password || u.port) return null;
    const path = u.pathname.replace(/\/$/, '').replace(/^\/%40(?=[\w.-]+\/(?:video|photo)\/\d+$)/i,'/@');
    let username = null;
    if (platform === 'Instagram') {
      const m = path.match(/^\/(?:(?!share\/)([\w.]+)\/)?(?:p|reel|reels|tv)\/[\w-]+$/);
      if (m) username = m[1] || null;
      else if (!/^\/share\/(?:(?:reel|p)\/)?[\w-]+$/.test(path)) return null;
    } else if (platform === 'TikTok') {
      const m = path.match(/^\/@([\w.-]+)\/(?:video|photo)\/\d+$/);
      const short = ['vm.tiktok.com','vt.tiktok.com'].includes(u.hostname) && /^\/[\w-]+$/.test(path);
      if (m) username = m[1];
      else if (!short && !/^\/t\/[\w-]+$/.test(path)) return null;
    } else if (platform === 'X / Twitter') {
      const m = path.match(/^\/([\w]+|i\/web)\/status\/\d+(?:\/(?:photo|video)\/\d+)?$/);
      if (!m) return null;
      if (!['i','i/web'].includes(m[1].toLowerCase())) username = m[1];
    } else {
      const keys = {'/watch':'v','/video.php':'v','/photo.php':'fbid','/photo':'fbid','/permalink.php':'story_fbid','/story.php':'story_fbid'};
      const key = keys[path];
      if (key) {
        const ids = u.searchParams.getAll(key);
        if (ids.length !== 1 || !(key === 'v' ? /^\d+$/ : /^[\w-]+$/).test(ids[0])) return null;
      } else if (!(u.hostname === 'fb.watch' && /^\/[\w-]+$/.test(path)) &&
        !/^\/(?:reels?\/\d+|share\/(?:(?:r|v|p)\/)?[\w-]+|(?:[\w.-]+\/)?videos\/\d+|(?:(?:groups\/)?[\w.-]+\/)?posts\/[\w-]+)$/.test(path)) return null;
    }
    return {platform,username,url:u.href};
  } catch { return null; }
}

function pastedText(raw) {
  const text = typeof raw === 'string' ? raw.trim() : '';
  const urls = text.match(/https?:\/\/[^\s<>"'“”]+/gi) || [];
  if (urls.length !== 1 || /^(?:\S+:)?\/\/\S*https?:\/\//i.test(text)) return text;
  const url = urls[0].replace(/[.,;!?)\]}…。，！]+$/, '');
  return detect(url) ? url : text;
}

function creditFor(post,manual='') {
  const name = manual.trim() ? manual.trim().replace(/^@/,'') : post?.username;
  if (!post || !name || !/^[A-Za-z0-9_.-]{1,100}$/.test(name) || !/\w/.test(name)) return '';
  return 'cr : @'+name+' ('+credits[post.platform]+' user)';
}
function withCredit(caption,cr) {
  const text = caption.trim();
  if (!text || !cr) return text || cr;
  return text.split(/\r?\n/).pop().trim() === cr ? text : text+'\n\n'+cr;
}
const links = {detect,pastedText,creditFor,withCredit};
if (typeof module !== 'undefined') module.exports = links;
else window.AllSaveLinks = links;
