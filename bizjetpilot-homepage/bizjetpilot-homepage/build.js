const { generateThumbnail } = require('./generate-thumbnails');
const fs=require('fs'),path=require('path');
const root=__dirname, out=path.join(root,'dist');fs.rmSync(out,{recursive:true,force:true});fs.mkdirSync(out,{recursive:true});fs.cpSync(path.join(root,'assets'),path.join(out,'assets'),{recursive:true});
for (const file of fs.readdirSync(root).filter(name => /^google[a-z0-9]+\.html$/.test(name))) {
  fs.copyFileSync(path.join(root, file), path.join(out, file));
}
const site='BizJet Pilot', desc='Independent business jet flight simulation news, reviews, tutorials and live streams for MSFS 2024 and X-Plane 12.';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const slug=s=>String(s).toLowerCase().replace(/[^a-z0-9-]/g,'-').replace(/-+/g,'-').replace(/^-|-$/g,'');
function md(s) {
  const inline = text => {
    const escaped = esc(text);

    return escaped
      .replace(
        /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
        (_, label, url) =>
          `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`
      )
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g, '<em>$1</em>');
  };
  const lines = String(s || '').split(/\r?\n/);
  const output = [];
  let paragraph = [];
  let list = null;

  function closeParagraph() {
    if (paragraph.length) {
      output.push('<p>' + paragraph.map(inline).join('<br>') + '</p>');
      paragraph = [];
    }
  }

  function closeList() {
    if (list) {
      output.push('</' + list + '>');
      list = null;
    }
  }

  for (const line of lines) {
    const trimmed = line.trim();
    const youtubeLink = trimmed.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
    const youtubeUrl = youtubeLink ? youtubeLink[2] : trimmed;

    const youtube = youtubeUrl.match(
      /^https?:\/\/(?:www\.)?(?:youtube\.com\/watch\?v=|youtube\.com\/shorts\/|youtu\.be\/)([a-zA-Z0-9_-]{11})(?:[&?].*)?$/
    );
    if (youtube) {
      closeParagraph();
      closeList();

      output.push(
        '<div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;margin:24px 0;border-radius:12px;">' +
        '<iframe src="https://www.youtube-nocookie.com/embed/' + youtube[1] + '"' +
        ' style="position:absolute;top:0;left:0;width:100%;height:100%;border:0;"' +
        ' title="YouTube video player" loading="lazy"' +
        ' allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"' +
        ' referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>' +
        '</div>'
      );

      continue;
    }
    if (!trimmed) {
      closeParagraph();
      closeList();
      continue;
    }
    const image = trimmed.match(/^!\[([^\]]*)\]\(<?(\/?assets\/[^)>]+\.(?:png|jpg|jpeg|webp|gif))>?\)$/i);
if (image && !image[2].startsWith('/')) image[2] = '/' + image[2];

    if (image) {
      closeParagraph();
      closeList();

      output.push(
        '<figure class="article-image">' +
        '<img src="' + esc(image[2]) + '" alt="' + esc(image[1]) + '" loading="lazy">' +
        '</figure>'
      );

      continue;
    }
    const heading = trimmed.match(/^(#{1,3})\s+(.+)$/);

    if (heading) {
      closeParagraph();
      closeList();
      const level = heading[1].length;
      output.push('<h' + level + '>' + inline(heading[2]) + '</h' + level + '>');
      continue;
    }

    const bullet = trimmed.match(/^[-*]\s+(.+)$/);
    const numbered = trimmed.match(/^\d+\.\s+(.+)$/);

    if (bullet || numbered) {
      closeParagraph();

      const type = bullet ? 'ul' : 'ol';

      if (list !== type) {
        closeList();
        output.push('<' + type + '>');
        list = type;
      }

      output.push('<li>' + inline((bullet || numbered)[1]) + '</li>');
      continue;
    }

    closeList();
    paragraph.push(trimmed);
  }

  closeParagraph();
  closeList();

  return output.join('\n');
}
function read(type){return fs.readdirSync(path.join(root,'content',type)).filter(x=>x.endsWith('.json')).map(f=>{let x=JSON.parse(fs.readFileSync(path.join(root,'content',type,f)));x.slug=slug(x.slug||f.replace('.json',''));x.type=type;return x}).filter(x=>x.status==='published').sort((a,b)=>(b.date||'').localeCompare(a.date||''));}
const all={
  news:read('news'),
  reviews:read('reviews'),
  tutorials:read('tutorials'),
  streams:read('streams'),
  resources:read('resources')
};
const now = new Date();

const upcomingStreams = all.streams
  .filter(stream => {
    if (!stream.date || !stream.time_utc) return false;

    const departure = new Date(`${stream.date}T${stream.time_utc}Z`);
    return !Number.isNaN(departure.getTime()) && departure >= now;
  })
  .sort((a, b) =>
    new Date(`${a.date}T${a.time_utc}Z`) -
    new Date(`${b.date}T${b.time_utc}Z`)
);

const nextStream = upcomingStreams[0] || null;
async function buildStreamThumbnails() {
  for (const stream of all.streams) {
    stream.generatedThumbnail = await generateThumbnail(stream);
  }
}
async function buildWebsite() {
  await buildStreamThumbnails();
const nav=[['Home','/'],['Live Streams','/live-streams/'],['News','/news/'],['Reviews','/reviews/'],['Tutorials','/tutorials/'],['Resources','/resources/'],['Contact','/contact/'],['Subscribe','/subscribe/']];
function shell(title,body,active='',description=desc){let links=nav.map(([n,u])=>`<a class="${active===n?'active':''}${n==='Subscribe'?' nav-subscribe':''}" href="${u}">${n}</a>`).join('');return `<!doctype html><html lang="en-GB"><head><meta name="google-site-verification" content="ybESyQcJPcGFHkgLvpm7PgGR7NfqB8Ahd6WCESGbWaI" /><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#062c32"><meta name="description" content="${esc(description)}"><meta property="og:title" content="${esc(title)} | ${site}"><meta property="og:description" content="${esc(description)}"><meta property="og:type" content="website"><meta property="og:image" content="https://bizjetpilot.me/assets/bizjetpilot-logo.png"><title>${esc(title)} | ${site}</title><link rel="icon" href="/assets/bizjetpilot-logo.png"><link rel="stylesheet" href="/styles.css"><script defer src="/script.js"></script></head><body><a class="skip" href="#main">Skip to content</a><header class="header"><div class="wrap headrow"><a class="brand" href="/"><img src="/assets/bizjetpilot-logo.png" alt="BizJet Pilot logo"><span><strong>BizJet<span class="green">Pilot</span></strong><small>BUSINESS AVIATION · VIRTUAL FLYING</small></span></a><button class="menu" aria-expanded="false" aria-controls="nav" aria-label="Toggle navigation">☰ Menu</button><nav id="nav" aria-label="Main navigation">${links}</nav></div></header><main id="main">${body}</main><footer><div class="wrap footergrid"><div><a class="brand" href="/"><img src="/assets/bizjetpilot-logo.png" alt=""><span><strong>BizJet<span class="green">Pilot</span></strong><small>Business Aviation in the Virtual World</small></span></a><p>Independent coverage of business aviation in flight simulation.</p></div><div><h3>Explore</h3><a href="/news/">News</a><a href="/reviews/">Reviews</a><a href="/tutorials/">Tutorials</a><a href="/live-streams/">Live Streams</a></div><div><h3>Information</h3><a href="/contact/">Contact</a><a href="/privacy/">Privacy</a><p>© ${new Date().getFullYear()} BizJet Pilot</p></div></div></footer></body></html>`}
function write(url,html){const dest=path.join(out,url==='/'?'':url.replace(/^\//,''));fs.mkdirSync(dest,{recursive:true});fs.writeFileSync(path.join(dest,'index.html'),html)}
const pill=(x)=>`<span class="pill">${esc(x)}</span>`;

function card(x){const urls={news:'news',reviews:'reviews',tutorials:'tutorials',streams:'live-streams'};const media=x.thumbnail?`<img src="${esc(x.thumbnail)}" alt="${esc(x.title)}" loading="lazy" style="width:100%;height:100%;object-fit:cover">`:x.type==='streams'?`<img src="${esc(x.generatedThumbnail || '/assets/livestream-template.png')}" alt="BizJet Pilot live stream artwork">`:`<div class="mediaicon">${{news:'✈',reviews:'★',tutorials:'◈'}[x.type]}</div>`;return `<a class="card" href="${esc(x.type === 'streams' && x.youtube_url ? x.youtube_url : `/${urls[x.type]}/${x.slug}/`)}"><div class="cardmedia">${media}</div><div class="cardbody">${pill(x.category||x.type)}<h3>${esc(x.title)}</h3><p>${esc(x.summary||'')}</p><div class="news-date">${x.date ? new Date(x.date+'T12:00:00').toLocaleDateString('en-GB',{month:'long',day:'numeric',year:'numeric'}).toUpperCase() : ''}</div><span class="cardmore">Read more →</span></div></a>`}
const section=(heading,items,url)=>`<section class="section"><div class="sectionhead"><h2>${heading}</h2><a href="${url}">View all →</a></div><div class="cards">${items.length?items.slice(0,3).map(card).join(''):'<div class="empty">New content is coming soon. Check back for updates.</div>'}</div></section>`;
let hero=`<section class="hero"><div class="wrap herogrid"><div class="herotext"><span class="eyebrow">LIVE STREAMS · NEWS · REVIEWS · TUTORIALS</span><h1>Business Aviation <em>in the Virtual World</em></h1><p>News, reviews, live streams and practical tutorials covering Business&nbsp;Jets in Microsoft Flight Simulator 2024 and X-Plane 12.</p><div class="actions"><a class="btn" href="/news/">Latest news →</a><a class="btn outline" href="/live-streams/">Upcoming live streams →</a></div></div></div></section>`;
let streamFeature=`<section class="section streamfeature"><div><span class="eyebrow">FLIGHT DECK LIVE</span><h2>Join the next flight</h2>${nextStream
  ? `<p><strong>${esc(nextStream.title)}</strong></p>
     <p>${esc(nextStream.from)} → ${esc(nextStream.to)} · ${esc(nextStream.aircraft)} · ${esc(nextStream.simulator)}</p>
     <p>${esc(nextStream.date)} at ${esc(nextStream.time_utc)} UTC</p>`
  : '<p>No upcoming livestreams are currently scheduled. Check back soon!</p>'}<a class="btn" href="/live-streams/">See live-stream schedule →</a></div><a href="/live-streams/"><img src="${esc(nextStream?.generatedThumbnail || '/assets/livestream-template.png')}" alt="${esc(nextStream?.title || 'BizJet Pilot live stream announcement artwork')}"></a></section>`;
write('/',shell('Home',hero+`<div class="wrap"><div class="quicklinks"><a href="/news/">✈ <b>Latest News</b><small>Sim and aviation updates</small></a><a href="/reviews/">☆ <b>In-depth Reviews</b><small>Aircraft and add-ons</small></a><a href="/tutorials/">◈ <b>Tutorials</b><small>Procedures and systems</small></a><a href="/live-streams/">◉ <b>Live Streams</b><small>Fly along on YouTube and Twitch</small></a></div><section class="section panel" aria-labelledby="mission-title"><h2 id="mission-title" class="green">Our Mission</h2><p>To make virtual business aviation more accessible, understandable and enjoyable through professional presentation, informative tutorials, realistic flight operations and trusted resources.</p></section>${section('Latest News',all.news,'/news/')}${section('Featured Reviews',all.reviews,'/reviews/')}${streamFeature}${section('Tutorials',all.tutorials,'/tutorials/')}</div>`,'Home'));
const tutorialAircraft = [
  {
    name: 'iniBuilds Global Jet',
    slug: 'global-jet',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Global-Jet.jpg'
  },
  {
    name: 'Cessna Citation Longitude',
    slug: 'citation-longitude',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Cessna-Longitude.jpg'
  },
  {
    name: 'Cirrus Vision Jet SF50',
    slug: 'vision-jet-sf50',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Cirrus-SF50.jpg'
  },
  {
    name: 'Embraer Praetor 600',
    slug: 'praetor-600',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Praetor-600.jpg'
  },
  {
    name: 'Embraer Phenom 300E',
    slug: 'phenom-300e',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Phenom-300E.jpg'
  },
  {
    name: 'Cessna Citation X',
    slug: 'citation-x',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Cessna-Citation-X.jpg'
  },
  {
    name: 'Bombardier Challenger 650',
    slug: 'challenger-650',
    simulator: 'X-Plane 12',
    image: '/assets/aircraft/Challenger-650.jpg'
  },
  {
    name: 'Airbus ACJ',
    slug: 'airbus-acj',
    simulator: 'MSFS 2024',
    image: '/assets/aircraft/Airbus-A319-ACJ.jpg'
  },
  {
    name: 'General Flight Simulation',
    slug: 'general-flight-simulation',
    simulator: 'MSFS 2024 & X-Plane 12',
    image: '/assets/aircraft/General-Flight-Simulation.jpg'
  }
];
function resourceCard(x) {
  const icons = {
    'External Website': '↗',
    'Downloadable Document': '↓',
    'Reference Article': '▤'
  };

  const labels = {
   'External Website': 'View Resource →',
   'Downloadable Document': 'View Document →',
   'Reference Article': 'Read Article →'
 };

  const media = x.thumbnail
    ? `<img src="${esc(x.thumbnail)}"
        alt="${esc(x.title)}"
        loading="lazy"
        style="width:100%;height:100%;object-fit:cover">`
    : `<div class="mediaicon">
        ${icons[x.resource_type] || '◈'}
       </div>`;

  return `
    <a class="card"
       href="/resources/${x.slug}/"
       data-category="${esc(x.category)}">
      <div class="cardmedia">${media}</div>
      <div class="cardbody">
        ${pill(x.category)}
        <h3>${esc(x.title)}</h3>
        ${x.provider
          ? `<p><strong>${esc(x.provider)}</strong></p>`
          : ''}
        <p>${esc(x.summary || '')}</p>
        ${x.aircraft ? pill(x.aircraft) : ''}
        ${x.simulator ? pill(x.simulator) : ''}
        <p>${esc(x.resource_type || '')}</p>
        <span class="cardmore">
          ${labels[x.resource_type] || 'View Resource →'}
        </span>
      </div>
    </a>`;
}
  function resourcesLanding() {
  const categories = [
    'Flight Simulators',
    'Flight Planning & Navigation',
    'Aircraft Resources',
    'Checklists & Quick Reference Guides',
    'Online Flying',
    'Flight Simulation Utilities',
    'Aircraft Developers',
    'Airports & Scenery'
  ];

  const items = [...all.resources].sort(
    (a, b) => a.title.localeCompare(b.title)
  );

  return `
    <div class="wrap interior">
      <div class="pagetop">
        <span class="eyebrow">FLIGHT SIM TOOLKIT</span>
        <h1>Resources</h1>
        <p>Explore our growing collection of useful websites,
        flight planning tools, aircraft documentation,
        downloadable guides and reference material for
        virtual business aviation.</p>
      </div>

      <div class="filterrow">
        <label for="search">Search resources</label>
        <input id="search" type="search"
          placeholder="Search resources…" data-filter>
      </div>

      <div class="filterrow">
        <label for="resource-category">Filter by category</label>
        <select id="resource-category" data-category-filter>
          <option value="">All Categories</option>
          ${categories.map(category => `
            <option value="${esc(category)}">
              ${esc(category)}
            </option>
          `).join('')}
        </select>
      </div>

      <div class="cards" data-list>
        ${items.length
          ? items.map(resourceCard).join('')
          : '<div class="empty">New resources are coming soon. Check back for updates.</div>'}
      </div>

      <p class="noresults" hidden>
        No matching resources found.
      </p>

      <section class="section panel">
        <h2>About our Resources</h2>
        <p>BizJet Pilot brings together useful resources
        for the virtual business aviation community.
        Third-party products, services and documentation
        remain the property of their respective providers.</p>
      </section>
    </div>`;
}
  function resourcePage(x) {
  return `
    <div class="wrap article">
      <a class="back" href="/resources/">
        ← All Resources
      </a>

      <span class="eyebrow">${esc(x.category)}</span>
      <h1>${esc(x.title)}</h1>

      <p class="lede">${esc(x.summary || '')}</p>

      <div class="meta">
        ${x.provider ? 'Provided by ' + esc(x.provider) : ''}
      </div>

      <div>
        ${x.resource_type ? pill(x.resource_type) : ''}
        ${x.aircraft ? pill(x.aircraft) : ''}
        ${x.simulator ? pill(x.simulator) : ''}
      </div>

      ${x.thumbnail
        ? `<figure class="article-image">
            <img src="${esc(x.thumbnail)}"
              alt="${esc(x.title)}">
           </figure>`
        : ''}

      <div class="articlebody">
        ${md(x.body)}
      </div>

      <div class="actions">
        ${x.website_url
          ? `<a class="btn"
                href="${esc(x.website_url)}"
                target="_blank"
                rel="noopener noreferrer">
                Visit Website ↗
             </a>`
          : ''}

        ${x.pdf_url
          ? `<a class="btn outline"
                href="${esc(x.pdf_url)}"
                target="_blank"
                rel="noopener noreferrer">
                Download PDF ↓
             </a>`
          : ''}
      </div>

      <p>
        <a class="back" href="/resources/">
          ← Back to Resources
        </a>
      </p>
    </div>`;
}

for (const x of all.resources) {
  write(
    '/resources/' + x.slug + '/',
    shell(
      x.title,
      resourcePage(x),
      'Resources',
      x.summary || desc
    )
  );
}
  function tutorialLanding() {
  return `
    <div class="wrap interior">
      <div class="pagetop">
        <span class="eyebrow">BIZJET PILOT FLIGHT TRAINING</span>
        <h1>Tutorials</h1>
        <p>Practical guides to aircraft systems, avionics, flight planning and business jet operations. Select your aircraft or explore our general flight simulation tutorials.</p>
      </div>

      <div class="filterrow">
        <label for="search">Search tutorial sections</label>
        <input id="search" type="search"
          placeholder="Search aircraft or simulator…" data-filter>
      </div>

      <div class="cards" data-list>
        ${tutorialAircraft.map(aircraft => {
          const count = all.tutorials.filter(
            x => x.aircraft === aircraft.name
          ).length;

          return `
            <a class="card" href="/tutorials/aircraft/${aircraft.slug}/">
              <div class="cardmedia">
                <img src="${esc(aircraft.image)}"
                  alt="${esc(aircraft.name)}"
                  loading="lazy"
                  style="width:100%;height:100%;object-fit:cover">
              </div>
              <div class="cardbody">
                ${pill(aircraft.simulator)}
                <h3>${esc(aircraft.name)}</h3>
                <p>${count === 0
                  ? 'Coming Soon'
                  : count + (count === 1 ? ' tutorial available' : ' tutorials available')}</p>
                <span class="cardmore">View Tutorials →</span>
              </div>
            </a>`;
        }).join('')}
      </div>

      <p class="noresults" hidden>No matching tutorial sections found.</p>
    </div>`;
}
function tutorialAircraftPage(aircraft) {
  const items = all.tutorials.filter(
    x => x.aircraft === aircraft.name
  );

  return `
    <div class="wrap interior">
      <a class="back" href="/tutorials/">
        ← All Tutorial Sections
      </a>

      <div class="pagetop">
        <span class="eyebrow">BIZJET PILOT FLIGHT TRAINING</span>
        <h1>${esc(aircraft.name)}</h1>
        ${pill(aircraft.simulator)}
        <p>Explore practical tutorials, procedures and training guides for ${esc(aircraft.name)}.</p>
      </div>

      <div class="filterrow">
        <label for="search">Search tutorials</label>
        <input id="search" type="search"
          placeholder="Search tutorials…" data-filter>
      </div>

      <div class="cards" data-list>
        ${items.length
          ? items.map(card).join('')
          : `<div class="empty">
              <h3>Coming Soon</h3>
              <p>Tutorials for this section are currently in development. Please check back soon.</p>
            </div>`}
      </div>

      <p class="noresults" hidden>No matching tutorials found.</p>
    </div>`;
}

for (const aircraft of tutorialAircraft) {
  write(
    '/tutorials/aircraft/' + aircraft.slug + '/',
    shell(
      aircraft.name + ' Tutorials',
      tutorialAircraftPage(aircraft),
      'Tutorials'
    )
  );
}
function listing(type,title,subtitle){const items=all[type];return `<div class="wrap interior"><div class="pagetop"><span class="eyebrow">BIZJET PILOT</span><h1>${title}</h1><p>${subtitle}</p></div><div class="filterrow"><label for="search">Search ${esc(title.toLowerCase())}</label><input id="search" type="search" placeholder="Search articles…" data-filter></div><div class="cards" data-list>${items.length?items.map(card).join(''):'<p>No published posts yet. Check back soon.</p>'}</div><p class="noresults" hidden>No matching articles found.</p></div>`}
for(const [type,title,subtitle] of [['news','News','Updates from business jet flight simulation, developers, aircraft and scenery releases.'],['reviews','Reviews','Independent assessments of aircraft, airports, software and flight simulation hardware.'],['tutorials','Tutorials','Practical guides to flight planning, avionics, aircraft operation and online flying.']]){write('/'+type+'/',shell(title,type==='tutorials'?tutorialLanding():listing(type,title,subtitle),title));for(const x of all[type]){const body=`<div class="wrap article">${x.pdf_url?`<p><a class="btn outline" href="${esc(x.pdf_url)}" target="_blank" rel="noopener noreferrer">Download PDF Guide ↓</a></p>`:''}<a class="back" href="${type==='tutorials' && tutorialAircraft.some(a=>a.name===x.aircraft)?'/tutorials/aircraft/'+tutorialAircraft.find(a=>a.name===x.aircraft).slug+'/':'/'+type+'/'}">← Back to ${type==='tutorials'?(x.aircraft||'Tutorials'):type}</a><span class="eyebrow">${esc(x.category||type)}</span><h1>${esc(x.title)}</h1><p class="lede">${esc(x.summary||'')}</p><div class="meta">${esc(x.date||'')} ${x.simulator?' · '+esc(x.simulator):''}</div><div class="articlebody">${md(x.body)}${x.article_image?`<figure style="margin:2rem 0"><img src="${esc(x.article_image)}" alt="${esc(x.image_caption||x.title)}" style="display:block;width:100%;height:auto;border-radius:12px">${x.image_caption?`<figcaption style="margin-top:.75rem;text-align:center;font-size:.9rem;color:#64748b">${esc(x.image_caption)}</figcaption>`:''}</figure>`:''}</div>${x.youtube_url?`<p><a class="btn" rel="noopener noreferrer" target="_blank" href="${esc(x.youtube_url)}">Watch on YouTube ↗</a></p>`:''}<a class="back" href="/${type}/">← Back to ${type}</a></div>`;write('/'+type+'/'+x.slug+'/',shell(x.title,body,title,x.summary||desc));}}
write('/live-streams/',shell('Live Streams',`<div class="wrap interior"><div class="pagetop"><span class="eyebrow">FLIGHT DECK LIVE</span><h1>Live Streams</h1><p>Weekly business jet flying, flight planning, online ATC and general flying chat.</p></div><div class="streamfeature standalone"><div><h2>Next departure</h2>${nextStream
  ? `<p><strong>${esc(nextStream.title)}</strong></p>
     <p>${esc(nextStream.from)} → ${esc(nextStream.to)} · ${esc(nextStream.aircraft)} · ${esc(nextStream.simulator)}</p>
     <p>${esc(nextStream.date)} at ${esc(nextStream.time_utc)} UTC</p>`
  : '<p>No upcoming livestreams are currently scheduled. Check back soon!</p>'}<p>Follow BizJet Pilot on YouTube and Twitch for live notifications.</p></div><img src="${esc(nextStream?.generatedThumbnail || '/assets/livestream-template.png')}" alt="${esc(nextStream?.title || 'BizJet Pilot livestream announcement')}"></div><h2>Previous Live Streams</h2><div class="cards">${all.streams.filter(stream => {
  if (!stream.youtube_url || !stream.date || !stream.time_utc) return false;
  const departure = new Date(`${stream.date}T${stream.time_utc}Z`);
  return !Number.isNaN(departure.getTime()) && departure < now;
}).map(card).join('') || '<p class="empty">No previous livestreams available yet.</p>'}</div></div>`,'Live Streams'));
for(const x of all.streams){write('/live-streams/'+x.slug+'/',shell(x.title,`<div class="wrap article"><a class="back" href="/live-streams/">← Live Streams</a><h1>${esc(x.title)}</h1><img class="wideimage" src="${esc(x.generatedThumbnail || '/assets/livestream-template.png')}" alt="Live stream artwork"><p>${esc(x.summary)}</p><dl class="flightdata"><dt>From</dt><dd>${esc(x.from)}</dd><dt>To</dt><dd>${esc(x.to)}</dd><dt>Aircraft</dt><dd>${esc(x.aircraft)}</dd><dt>Simulator</dt><dd>${esc(x.simulator)}</dd><dt>Date / UTC</dt><dd>${esc(x.date)} ${esc(x.time_utc)}</dd></dl>${x.youtube_url?`<a class="btn" href="${esc(x.youtube_url)}">Watch on YouTube ↗</a>`:''}${x.twitch_url?`<a class="btn outline" href="${esc(x.twitch_url)}">Watch on Twitch ↗</a>`:''}</div>`,'Live Streams'))}
write(
  '/resources/',
  shell('Resources', resourcesLanding(), 'Resources')
);
write('/contact/',shell('Contact',`<div class="wrap interior narrow"><div class="pagetop"><span class="eyebrow">GET IN TOUCH</span><h1>Contact BizJet Pilot</h1><p>News tips, review enquiries, developer announcements, collaboration opportunities or feedback are all welcome.</p></div><div class="panel"><h2>Send an enquiry</h2><p>Email us at contact@bizjetpilot.me.</p><a class="btn" href="mailto:contact@bizjetpilot.me">Email BizJet Pilot</a></div><section class="panel contact-form-panel" aria-labelledby="form-title">
<h2 id="form-title">Send us a message</h2>
<p>Use this form to get in touch directly from the website.</p>
<form class="contact-form" action="https://formspree.io/f/xeaayqvy" method="post">
<label for="contact-name">Your name (required)</label>
<input id="contact-name" name="name" autocomplete="name" required>
<label for="contact-email">Your email (required)</label>
<input id="contact-email" name="email" type="email" autocomplete="email" required>
<label for="contact-subject">Subject (optional)</label>
<input id="contact-subject" name="subject">
<label for="contact-message">Your message (required)</label>
<textarea id="contact-message" name="message" rows="6" required></textarea>
<button class="btn" type="submit">Send message</button>
</form>
</section></div>`,'Contact'));

write('/subscribe/',shell('Subscribe',`<div class="wrap interior narrow">
<h1>Subscribe</h1>

<p>Stay connected with BizJet Pilot and receive the latest updates from the world of virtual business aviation, tailored to your interests.</p>

<iframe
  title="BizJet Pilot subscription form"
  width="100%"
  height="1600"
  src="https://541b8a1a.sibforms.com/v2/serve/MUIFAOuNKGYRmqngvVtbOs4jvdezMh7Vo3BYNaYP6EK9v64-jKOuNaRZc7s4SzPDQJHPcxTmhm5NrrEfyo3UzZnSC9og0jEvKNe6Rr3NjmKTkKIm81i0041lwJf8Ie8MUccEVthetJEBaVP5TW-dCG3w5Ykgt7Wf9uIwH9ThoxWLYRZRzr6pxyFNEvAVSTwI10m60NtANXT1NaHWWQ=="
  frameborder="0"
  scrolling="auto"
  style="display:block;width:100%;max-width:600px;margin:24px auto;border:0;">
</iframe>

</div>`,'Subscribe'));


write('/privacy/',shell('Privacy',`<div class="wrap interior narrow">
<h1>Privacy Policy</h1>

<p><strong>Last updated:</strong> 25 December 2026</p>

<p><strong>BizJet Pilot</strong> is a flight simulation website covering business aviation, livestreams, news, reviews, tutorials and downloadable resources.</p>

<h2>Who we are</h2>

<p>BizJet Pilot is operated by Simon Forrister, based in the United Kingdom, who is the data controller responsible for the personal information processed through this website.</p>

<p>For privacy enquiries, please contact <a href="mailto:contact@bizjetpilot.me">contact@bizjetpilot.me</a>.</p>

<h2>Website hosting</h2>

<p>This website is hosted by Cloudflare Pages. Cloudflare may process technical information, including IP addresses and request logs, to deliver, secure and operate the website.</p>

<h2>Email subscriptions</h2>

<p>Visitors may voluntarily subscribe to receive email updates from BizJet Pilot based on their selected interests, including:</p>

<ul>
<li>News</li>
<li>Reviews</li>
<li>Tutorials</li>
<li>Resources</li>
<li>Live Streams</li>
</ul>

<p>When you subscribe, we collect your email address, first name if provided, subscription preferences and information necessary to record and manage your consent.</p>

<p>We use this information to administer your subscription and deliver the communications you have requested.</p>

<h2>Lawful basis for processing</h2>

<p>We process personal information for email subscriptions on the basis of your consent under the UK General Data Protection Regulation (UK GDPR).</p>

<p>We use a double opt-in process, requiring you to confirm your subscription by clicking a verification link sent to your email address.</p>

<p>You may withdraw your consent at any time. Withdrawal does not affect the lawfulness of processing carried out before consent was withdrawn.</p>

<p>Where necessary, technical information may be processed on the basis of our legitimate interests in operating, maintaining and protecting the website and subscription service.</p>

<h2>Email delivery and subscription management</h2>

<p>BizJet Pilot uses Brevo to manage mailing lists, subscriber preferences and email communications.</p>

<p>Brevo processes subscriber information on our behalf to provide these services. Brevo may also process certain information for its own platform security and other purposes described in its privacy policy.</p>

<p>Further information is available in the <a href="https://www.brevo.com/legal/privacypolicy/">Brevo Privacy Policy</a>.</p>

<h2>Cloudflare Turnstile</h2>

<p>Our subscription form uses Cloudflare Turnstile to help prevent automated submissions, spam and abuse.</p>

<p>Cloudflare may process technical information relating to your browser, device and connection to determine whether a submission is genuine.</p>

<p>Further information is available in the <a href="https://www.cloudflare.com/privacypolicy/">Cloudflare Privacy Policy</a>.</p>

<h2>Google and YouTube integration</h2>

<p>BizJet Pilot uses the YouTube Data API to manage livestreams on the BizJet Pilot YouTube channel. The integration is operated by the website owner and is not available for visitors to connect their own YouTube accounts.</p>

<p>When the website owner authorises the integration through Google, the application may access YouTube channel information and create or manage scheduled livestreams, including their titles, descriptions, scheduled times and thumbnails.</p>

<p>Google OAuth authorisation credentials are used to authenticate these requests. They are not displayed to website visitors or intentionally published in the website's source code.</p>

<p>The integration does not request access to visitors' Google accounts. Visitors do not need to sign in with Google to use this website.</p>

<h2>Data sharing and retention</h2>

<p>BizJet Pilot does not sell subscriber personal information. Information may be shared with service providers where necessary to operate the website, manage subscriptions, deliver communications or comply with legal obligations.</p>

<p>Subscriber information is retained while your subscription remains active. Unconfirmed subscription information is retained only for as long as necessary to administer the confirmation process.</p>

<p>Following an unsubscribe request, limited information may be retained to record your withdrawal of consent, prevent further unwanted communications and meet applicable legal obligations.</p>

<p>Google authorisation credentials are used only to operate the YouTube integration. They are not sold or used for advertising. Credentials are retained while the integration is authorised and may be deleted when the integration is disconnected.</p>

<h2>International data transfers</h2>

<p>Our third-party service providers may process personal information outside the United Kingdom. Where applicable, international transfers must be subject to appropriate safeguards under UK data protection legislation.</p>

<p>You may contact us for further information about the safeguards applicable to your personal information.</p>

<h2>Unsubscribing</h2>

<p>You may unsubscribe from BizJet Pilot email communications at any time using the unsubscribe link included in our subscription emails or by contacting us directly.</p>

<p>You may also contact us to request changes to your subscription preferences.</p>

<h2>Your data protection rights</h2>

<p>Under applicable UK data protection legislation, you may have the right to:</p>

<ul>
<li>Access your personal information.</li>
<li>Request correction of inaccurate information.</li>
<li>Request deletion of your personal information.</li>
<li>Request restriction of processing.</li>
<li>Object to certain processing activities.</li>
<li>Request data portability where applicable.</li>
<li>Withdraw your consent at any time.</li>
</ul>

<p>To exercise your rights, please contact <a href="mailto:contact@bizjetpilot.me">contact@bizjetpilot.me</a>.</p>

<p>You also have the right to lodge a complaint with the Information Commissioner's Office (ICO), the UK data protection supervisory authority.</p>

<p>Further information is available at <a href="https://ico.org.uk/">ico.org.uk</a>.</p>

<h2>Third-party services</h2>

<p>Links to YouTube, Twitch and other external services are subject to their respective privacy policies. Visitors who use those services should review the applicable policies.</p>

<p>Google's privacy policy is available at <a href="https://policies.google.com/privacy">Google Privacy Policy</a>.</p>

<h2>Contact</h2>

<p>For questions about this Privacy Policy, your subscription, your personal information or the YouTube integration, please contact:</p>

<p><strong>Simon Forrister</strong><br>
BizJet Pilot<br>
United Kingdom<br>
<a href="mailto:contact@bizjetpilot.me">contact@bizjetpilot.me</a></p>

<h2>Updates</h2>

<p>This policy may be updated when website features, legal requirements or data-processing practices change. The revision date at the top of this page indicates when it was last updated.</p>

</div>`,'Privacy'));
fs.copyFileSync(path.join(root,'styles.css'),path.join(out,'styles.css'));fs.copyFileSync(path.join(root,'script.js'),path.join(out,'script.js'));
fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nAllow: /\n');console.log('Built '+Object.values(all).flat().length+' published posts into '+out);
}

buildWebsite().catch(error => {
  console.error('Website build failed:', error);
  process.exitCode = 1;
});
