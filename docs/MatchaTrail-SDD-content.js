const features = [
  ['F-01','Accounts and roles (Standard Feature)','Explorer registration, sign-in, profile and password changes, and POST logout. Roles control dashboard and route access.','Explorer, Owner','User, django_session'],
  ['F-02','Café listings','Create a draft, edit, publish, archive and restore an owned café. An archived listing is hidden from new discovery and visits.','Owner','User, Cafe'],
  ['F-03','Hours and menu','Maintain weekly hours, drink names, PHP prices and availability. Renaming a listed drink preserves the original recorded label on historic visits.','Owner','Cafe, CafeHour, MenuItem'],
  ['F-04','Café discovery','Search published cafés by name, address or city. Drafts and archived cafés are hidden.','Explorer','Cafe'],
  ['F-05','Café details','Show address, hours, optional public contacts and available priced drinks. A menu link preselects the café and drink. The proposed map is excluded.','Explorer','Cafe, CafeHour, MenuItem'],
  ['F-06','Favorites','Save a previously visited café, remove it, or view the personal Favorites list. Duplicate saves use the existing record.','Explorer','User, Cafe, Favorite, CheckIn'],
  ['F-07','Check-ins and visit history (Core Feature)','Create, read, edit and delete personal visits. Select a café drink or enter a manual label. QR check-in is Future Work.','Explorer','User, Cafe, CheckIn, MenuItem, Review'],
  ['F-08','Reviews and ratings','Save one rating and optional notes for each visit through the visit form. The review uses the visit key.','Explorer','CheckIn, Review'],
  ['F-09','Matcha Passport','Display private boarding passes and visit-derived stamps that link to tickets. Persistent milestone badges are Future Work.','Explorer','User, Cafe, CheckIn, MenuItem, Review'],
  ['F-10','Dashboards and visitor records','Show Explorer summaries and Owner-scoped visit totals, ratings, drink counts, guestbook entries and recent feedback.','Explorer, Owner','User, Cafe, CheckIn, MenuItem, Review']
];

const rules = [
  ['BR-01','An account and its MatchaTrail profile use one custom User row. Username and email are case-insensitively unique.','User','Database primary key and unique expressions on lower(username) and lower(email).'],
  ['BR-02','The account role is Explorer or Owner. Public registration creates an Explorer.','User','Database role CHECK and Django public registration.'],
  ['BR-03','A café has at most one owner. An Owner-created draft is assigned to the signed-in Owner. Existing cafés may be unassigned.','User, Cafe','Nullable owner foreign key. Django Owner role check and assignment in draft creation.'],
  ['BR-04','Owners can update, publish, archive and restore only their own cafés. Café names are unique.','Cafe','Owner-only routes and café lookup scoped to the signed-in user. Database UNIQUE on name.'],
  ['BR-05','Café price range is Budget, Mid-range or Premium.','Cafe','Django field and form choices for codes 1, 2 and 3.'],
  ['BR-06','Coordinate validation is excluded from this release. Café locations use an address and city.','Cafe','Address and city fields. No latitude or longitude columns.'],
  ['BR-07','A café has at most one hours record per weekday. Weekday values range from 0 to 6.','CafeHour','Database UNIQUE (cafe_id, weekday) and weekday CHECK.'],
  ['BR-08','Open and close times are either both null or both set and unequal. Earlier closing times indicate the next day.','CafeHour','Database paired-time CHECK. Django weekly-hours form validates the pair.'],
  ['BR-09','A price must be nonnegative when stored. Available and unavailable listings require a price.','MenuItem','Database price CHECK and Django catalogue price validation.'],
  ['BR-10','A café cannot duplicate an exact drink identity. Renaming archives the old listing and preserves its historical label.','Cafe, MenuItem','Database UNIQUE (cafe_id, identity_key). Django derives the key from the exact label.'],
  ['BR-11','An Explorer can save a visited café once and remove only their own Favorite.','User, Cafe, CheckIn, Favorite','Database UNIQUE (user_id, cafe_id). Django checks visit ownership and scopes removal.'],
  ['BR-12','Visits are manually reported using a listed or manually entered drink. QR check-in is Future Work.','CheckIn, MenuItem','Django check-in form. No QR method field or flow.'],
  ['BR-13','Only an Explorer can create a check-in. One visit is allowed per Explorer, café and date. Future dates are rejected.','User, CheckIn','Explorer-only route, Django date and duplicate checks, and database UNIQUE (user_id, cafe_id, visited_on).'],
  ['BR-14','Each review belongs to one existing visit. A visit can have at most one review row.','CheckIn, Review','Database shared primary and foreign key on Review.checkin_id.'],
  ['BR-15','The selected drink belongs to the visited café. An Explorer can edit or delete only their own visit and linked review.','CheckIn, MenuItem, Review','Same-café form validation, scoped visit lookup and transactional normalized writes.'],
  ['BR-16','A visit has one whole-number rating from 1 to 5, with optional notes. The rating is synchronized with its review.','CheckIn, Review','Database rating CHECKs on both tables, Django rating choices and synchronized writes.'],
  ['BR-17','Future Work: badge definitions with unique names and check-in thresholds.','Badge (deferred)','No badge definition table or threshold enforcement.'],
  ['BR-18','Future Work: an Explorer earns a particular persistent badge only once.','UserBadge (deferred)','No persisted badge award records.'],
  ['BR-19','Future Work: award a persistent badge when an Explorer reaches a predefined visit milestone.','CheckIn, UserBadge (deferred)','No milestone award flow. Stamps derive from visits.'],
  ['BR-20','Referenced cafés and menu items retain visit history. Owners archive listings. Deleting a visit removes its review.','Cafe, MenuItem, CheckIn, Review','Django PROTECT for visit references and CASCADE for the review. Foreign keys enforce integrity.'],
  ['BR-21','An Explorer sees their own Passport. Owners see visit feedback from their assigned cafés. Public review browsing and visit photos are excluded.','User, Cafe, CheckIn, Review','Authentication, role checks and Explorer- or Owner-scoped queries.'],
  ['BR-22','Tickets and stamps derive from visits and their normalized details. Editing preserves the visit ID and creation timestamp.','CheckIn, MenuItem, Review','Django reads with a retained-detail fallback. Updates target the existing visit.'],
  ['BR-23','Only published cafés appear in discovery and are selectable for new visits. Check-ins do not require GPS.','Cafe, CheckIn','Discovery and new-visit querysets filter active cafés. No GPS verification.']
];

const entities = [
  ['accounts_user','Custom account, role, contact details and Django authentication fields.'],
  ['checkins_cafe','Café listing, optional owner, public contacts and visibility.'],
  ['checkins_cafehour','Opening and closing times for one café and weekday.'],
  ['checkins_menuitem','Café-specific drink identity, listing state, description and price.'],
  ['checkins_checkin','One Explorer’s dated visit and retained visit details.'],
  ['checkins_review','Visit-linked rating and notes. The visit ID is also the primary key.'],
  ['checkins_favorite','A unique café saved by one Explorer.']
];

const relationships = [
  ['User → Cafe','0..1 : 0..*','One user can own many cafés. A café has 0..1 owner (SET_NULL).'],
  ['User → CheckIn','1 : 0..*','Each visit belongs to one user (CASCADE).'],
  ['Cafe → CheckIn','1 : 0..*','Each visit belongs to one café (PROTECT).'],
  ['Cafe → CafeHour','1 : 0..7','Each schedule row belongs to one café (CASCADE).'],
  ['Cafe → MenuItem','1 : 0..*','Each menu identity belongs to one café (CASCADE).'],
  ['MenuItem → CheckIn','0..1 : 0..*','A visit can link to 0..1 menu identity (PROTECT).'],
  ['CheckIn → Review','1 : 0..1','Each review belongs to one visit (shared PK, CASCADE).'],
  ['User → Favorite','1 : 0..*','Each Favorite belongs to one user (CASCADE).'],
  ['Cafe → Favorite','1 : 0..*','Each Favorite refers to one café (CASCADE).']
];

const dictionary = {
  accounts_user: [
    ['id','BIGINT IDENTITY','PK','Account identifier.'],
    ['password','VARCHAR(128)','NOT NULL','Django password hash or unusable-password marker.'],
    ['last_login','TIMESTAMPTZ','NULL','Most recent successful login.'],
    ['username','VARCHAR(150)','NOT NULL, UNIQUE; UNIQUE lower(username)','Account sign-in name.'],
    ['email','VARCHAR(254)','NOT NULL; UNIQUE lower(email)','Account email address.'],
    ['first_name','VARCHAR(150)','NOT NULL','Django permits a blank first name.'],
    ['last_name','VARCHAR(150)','NOT NULL','Django permits a blank last name.'],
    ['contact_number','VARCHAR(32)','NOT NULL; blank allowed','Personal profile contact.'],
    ['role','VARCHAR(10)','NOT NULL; CHECK explorer or owner','Django default explorer.'],
    ['is_superuser','BOOLEAN','NOT NULL','Django default false. Indicates unrestricted Django permissions.'],
    ['is_staff','BOOLEAN','NOT NULL','Django default false. Indicates Django admin access eligibility.'],
    ['is_active','BOOLEAN','NOT NULL','Django default true. Indicates an active account.'],
    ['date_joined','TIMESTAMPTZ','NOT NULL','Account creation time. Django default current time.']
  ],
  checkins_cafe: [
    ['id','BIGINT IDENTITY','PK','Café identifier.'],
    ['name','VARCHAR(120)','NOT NULL, UNIQUE','Listing name.'],
    ['address','VARCHAR(255)','NOT NULL','Street address.'],
    ['city','VARCHAR(80)','NOT NULL','Django default Cebu City.'],
    ['price_range','VARCHAR(1)','NOT NULL; Django choices 1, 2, 3','Django default 2.'],
    ['description','TEXT','NOT NULL; blank allowed','Listing description.'],
    ['owner_id','BIGINT','NULL, FK → accounts_user.id; SET_NULL','Assigned Owner, when present.'],
    ['is_active','BOOLEAN','NOT NULL; incompatible with is_archived = true','Published and selectable for new visits when true. Django default true. Owner-created drafts start false.'],
    ['is_archived','BOOLEAN','NOT NULL; DEFAULT false','Archived listings must be inactive.'],
    ['public_phone','VARCHAR(32)','NOT NULL; DEFAULT empty string','Optional published phone.'],
    ['public_email','VARCHAR(254)','NOT NULL; DEFAULT empty string','Optional published email, validated by the café form.']
  ],
  checkins_cafehour: [
    ['id','BIGINT IDENTITY','PK','Schedule row identifier.'],
    ['cafe_id','BIGINT','NOT NULL, FK → checkins_cafe.id; CASCADE','Café to which the row applies.'],
    ['weekday','SMALLINT','NOT NULL; CHECK 0–6','Monday = 0 through Sunday = 6.'],
    ['opens_at','TIME WITHOUT TIME ZONE','NULL; paired-time CHECK','Local opening time, or null when closed.'],
    ['closes_at','TIME WITHOUT TIME ZONE','NULL; paired-time CHECK','An earlier closing time indicates the next day.']
  ],
  checkins_menuitem: [
    ['id','BIGINT IDENTITY','PK','Drink identity identifier.'],
    ['cafe_id','BIGINT','NOT NULL, FK → checkins_cafe.id; CASCADE','Café that owns the drink identity.'],
    ['display_name','VARCHAR(100)','NOT NULL','Exact recorded drink label.'],
    ['identity_key','VARCHAR(64)','NOT NULL; UNIQUE with cafe_id','Lowercase SHA-256 hex digest of the exact label.'],
    ['description','TEXT','NOT NULL; DEFAULT empty string','Optional drink description.'],
    ['price','NUMERIC(8,2)','NULL; CHECK price ≥ 0 when set','PHP price. Required for available or unavailable listings.'],
    ['status','VARCHAR(12)','NOT NULL; DEFAULT unlisted; CHECK allowed values','unlisted, available, unavailable or archived.']
  ],
  checkins_checkin: [
    ['id','BIGINT IDENTITY','PK','Visit identifier.'],
    ['user_id','BIGINT','NOT NULL, FK → accounts_user.id; CASCADE','Explorer who recorded the visit.'],
    ['cafe_id','BIGINT','NOT NULL, FK → checkins_cafe.id; PROTECT','Café visited.'],
    ['menu_item_id','BIGINT','NULL, FK → checkins_menuitem.id; PROTECT','Normalized café-specific drink identity.'],
    ['drink_name','VARCHAR(100)','NOT NULL','Retained exact drink label.'],
    ['rating','SMALLINT','NOT NULL; CHECK 1–5','Retained rating, synchronized with Review.'],
    ['notes','TEXT','NOT NULL; blank allowed','Retained visit notes. Django limit of 500 characters.'],
    ['visited_on','DATE','NOT NULL; UNIQUE with user_id and cafe_id','Date of visit. Django default local date.'],
    ['created_at','TIMESTAMPTZ','NOT NULL','Set by Django when the visit is created.'],
    ['updated_at','TIMESTAMPTZ','NOT NULL','Set by Django when the visit is saved.']
  ],
  checkins_review: [
    ['checkin_id','BIGINT','PK, FK → checkins_checkin.id; CASCADE','Identifies the visit and its review. No separate sequence.'],
    ['rating','SMALLINT','NOT NULL; CHECK 1–5','Visit rating.'],
    ['notes','TEXT','NOT NULL; blank allowed','Optional notes. Django limit of 500 characters.']
  ],
  checkins_favorite: [
    ['id','BIGINT IDENTITY','PK','Favorite identifier.'],
    ['user_id','BIGINT','NOT NULL, FK → accounts_user.id; CASCADE','Explorer who saved the café.'],
    ['cafe_id','BIGINT','NOT NULL, FK → checkins_cafe.id; CASCADE','Saved café. Unique together with user_id.']
  ]
};

const tableNotes = {
  checkins_cafehour: 'Database: UNIQUE (cafe_id, weekday), checkins_cafe_one_hours_per_day. Both times must be null or set and unequal.',
  checkins_menuitem: 'Database: UNIQUE (cafe_id, identity_key), checkins_menu_item_cafe_identity. Available and unavailable listings require a non-null price.',
  checkins_checkin: 'Database: UNIQUE (user_id, cafe_id, visited_on), checkins_one_per_cafe_per_day.',
  checkins_favorite: 'Database: UNIQUE (user_id, cafe_id), checkins_favorite_user_cafe.',
};

function renderTable(target, headers, widths, rows, centered = []) {
  const table = document.createElement('table');
  const columns = table.createTHead();
  const row = columns.insertRow();
  const group = document.createElement('colgroup');
  widths.forEach(width => {
    const column = document.createElement('col');
    column.style.width = width + '%';
    group.append(column);
  });
  table.prepend(group);
  headers.forEach(label => {
    const heading = document.createElement('th');
    heading.scope = 'col';
    heading.textContent = label;
    row.append(heading);
  });
  const body = table.createTBody();
  rows.forEach(values => {
    const tr = body.insertRow();
    values.forEach((value, index) => {
      const cell = tr.insertCell();
      cell.textContent = value;
      if (centered.includes(index)) cell.className = 'center';
    });
  });
  target.append(table);
}
function renderDictionary(id, names) {
  const target = document.getElementById(id);
  names.forEach(name => {
    const heading = document.createElement('h3');
    heading.textContent = 'Table: ' + name;
    target.append(heading);
    renderTable(target, ['Column Name','Data Type','Constraints','Description'], [23,19.8,31.5,25.7], dictionary[name]);
    if (tableNotes[name]) {
      const note = document.createElement('p');
      note.className = 'table-note';
      note.textContent = tableNotes[name];
      target.append(note);
    }
  });
}

const featureHeaders = ['ID','Feature','Description','User','Tables Used'];
renderTable(document.getElementById('features-first'), featureHeaders, [8,18.7,31.5,17.6,24.2], features.slice(0,3), [0]);
renderTable(document.getElementById('features-rest'), featureHeaders, [8,18.7,31.5,17.6,24.2], features.slice(3), [0]);
const ruleHeaders = ['Rule ID','Business Rule','Related Entity','Enforcement'];
renderTable(document.getElementById('rule-table-first'), ruleHeaders, [9.6,42.7,16,31.7], rules.slice(0,12), [0]);
renderTable(document.getElementById('rule-table-rest'), ruleHeaders, [9.6,42.7,16,31.7], rules.slice(12), [0]);
renderTable(document.getElementById('entity-table'), ['Entity','Description'], [23.5,76.5], entities);
const relationshipHeaders = ['Relationship','Cardinality','Description'];
renderTable(document.getElementById('relationship-table-first'), relationshipHeaders, [28,16,56], relationships.slice(0,3), [1]);
renderTable(document.getElementById('relationship-table-rest'), relationshipHeaders, [28,16,56], relationships.slice(3), [1]);
renderDictionary('dictionary-user', ['accounts_user']);
renderDictionary('dictionary-catalog', ['checkins_cafe','checkins_cafehour']);
renderDictionary('dictionary-menu', ['checkins_menuitem','checkins_favorite']);
renderDictionary('dictionary-visits', ['checkins_checkin','checkins_review']);

const pages = [...document.querySelectorAll('.page')];
const contents = document.querySelector('.contents');
pages.forEach((page, index) => {
  const footer = document.createElement('footer');
  footer.textContent = index + 1;
  page.append(footer);
  if (page.id) {
    const link = document.createElement('a');
    link.href = '#' + page.id;
    const label = document.createElement('span');
    label.textContent = page.querySelector('h1').textContent;
    const number = document.createElement('span');
    number.textContent = index + 1;
    link.append(label, document.createElement('i'), number);
    contents.append(link);
  }
});

const diagram = document.getElementById('erd');
const ns = 'http://www.w3.org/2000/svg';
function shape(tag, attributes, content) {
  const element = document.createElementNS(ns, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (content) element.textContent = content;
  diagram.append(element);
  return element;
}
function connect(points, first, last) {
  shape('polyline', { class: 'erd-line', points: points.map(point => point.join(',')).join(' ') });
  marker(points[0], points[1], first);
  marker(points.at(-1), points.at(-2), last);
}
function marker([x,y], [nextX,nextY], kind) {
  const dx = Math.sign(nextX-x);
  const dy = Math.sign(nextY-y);
  const point = (on, cross) => [x+on*dx-cross*dy,y+on*dy+cross*dx];
  const line = (a,b) => shape('polyline', { class: 'erd-line', points: [a,b].map(p => p.join(',')).join(' ') });
  if (kind === 'many') {
    line(point(0,-4.5),point(8,0));
    line(point(0,4.5),point(8,0));
  } else {
    line(point(4,-5),point(4,5));
  }
  if (kind === 'one') {
    line(point(10,-5),point(10,5));
  } else {
    const [cx,cy] = point(11,0);
    shape('circle', { cx, cy, r: 2.6, stroke: '#394550', 'stroke-width': 1.2, fill: '#fff' });
  }
}
connect([[166,60],[234,60]], 'one','many');
connect([[574,60],[380,60]], 'one','many');
connect([[166,112],[574,112]], 'optional','many');
connect([[166,215],[232,215]], 'one','many');
connect([[574,136],[463,136],[463,228],[382,228]], 'one','many');
connect([[574,170],[536,170],[536,267],[482,267],[482,296]], 'one','many');
connect([[650,232],[650,351]], 'one','many');
connect([[409,336],[382,336]], 'optional','many');
connect([[166,383],[190,383],[190,354],[232,354]], 'optional','one');

function box(name,x,y,w,columns) {
  const height = 22 + 18*columns.length;
  shape('rect', { x,y,width:w,height,class:'erd-box' });
  shape('rect', { x,y,width:w,height:22,fill:'#1b3556' });
  shape('rect', { x,y:y+22,width:34,height:height-22,fill:'#ecf2f9' });
  shape('text', { x:x+w/2,y:y+15,'text-anchor':'middle',class:'erd-title' },name);
  shape('line', { x1:x+34,y1:y+22,x2:x+34,y2:y+height,class:'erd-grid' });
  columns.forEach(([label,key],i) => {
    const top = y + 22 + i*18;
    shape('line', { x1:x,y1:top,x2:x+w,y2:top,class:'erd-grid' });
    shape('text', { x:x+4,y:top+13,class:'erd-key' },key);
    shape('text', { x:x+40,y:top+13,class:'erd-label' },label);
  });
}
const fields = (...columns) => columns.map(column => Array.isArray(column) ? column : [column]);
box('accounts_user',10,12,156,fields(['id','PK'],'password','last_login','username','email','first_name','last_name','contact_number','role','is_superuser','is_staff','is_active','date_joined'));
box('checkins_favorite',234,12,146,fields(['id','PK'],['user_id','FK'],['cafe_id','FK']));
box('checkins_cafe',574,12,160,fields(['id','PK'],'name','address','city','price_range','description',['owner_id','FK'],'is_active','is_archived','public_phone','public_email'));
box('checkins_checkin',232,185,150,fields(['id','PK'],['user_id','FK'],['cafe_id','FK'],['menu_item_id','FK'],'drink_name','rating','notes','visited_on','created_at','updated_at'));
box('checkins_menuitem',409,296,150,fields(['id','PK'],['cafe_id','FK'],'display_name','identity_key','description','price','status'));
box('checkins_review',10,350,156,fields(['checkin_id','PK/FK'],'rating','notes'));
box('checkins_cafehour',574,351,160,fields(['id','PK'],['cafe_id','FK'],'weekday','opens_at','closes_at'));
