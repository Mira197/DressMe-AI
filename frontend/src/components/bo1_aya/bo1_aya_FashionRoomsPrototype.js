/* Local-only design prototype. No application imports, requests or persistence.
 * Future React boundaries: RoomCatalogue / RoomStage / CollectionSpotlight /
 * PreviewArticleSheet. Room mapping is presentation, NOT a CLIP taxonomy.
 */
const rooms = [
  { id:"wardrobe", name:"The Wardrobe Room", short:"Votre vestiaire", subtitle:"Les pièces que vous aimez. L’espace qu’elles méritent.", note:"Portants, mailles & silhouettes", accent:"#865968",
    corners:[["Knit & Tops","Tops & Knitwear","Portant des hauts"],["Dress Avenue","Dresses","Portant des robes"],["Outerwear Lab","Jackets & Coats","Vestiaire des manteaux"],["Denim & Bottoms","Jeans & Bottoms","Étagère des pantalons"],["Sport Corner","Sportswear","Zone sportswear"]] },
  { id:"beauty", name:"The Beauty Room", short:"Vos rituels", subtitle:"Une coiffeuse pour les petits rituels, rien qu’à vous.", note:"Parfums, soins & petits rituels", accent:"#bb807c",
    corners:[["Perfume Bar","Parfums","Étagère à parfums"],["Makeup Artist Studio","Maquillage","Tiroir de maquillage"],["Skincare Spa","Soins","Produits de soin"],["Nail Bar","Manucure","Présentoir de vernis"],["Hair Accessories","Accessoires cheveux","Accessoires cheveux"]] },
  { id:"sneaker", name:"The Sneaker Room", short:"À chaque pas", subtitle:"Les belles paires ne restent pas dans leurs boîtes.", note:"Sneaker wall & belles paires", accent:"#667365",
    corners:[["Sneaker Station","Sneakers","Niches sneakers"],["Shoe Gallery","Chaussures","Présentoir chaussures"]] },
  { id:"accessories", name:"The Accessories Room", short:"Les détails précieux", subtitle:"Les détails qui transforment une silhouette.", note:"Sacs, bijoux & objets précieux", accent:"#9a7954",
    corners:[["Bag Boutique","Sacs","Étagères à sacs"],["Jewelry Box","Bijoux","Vitrine à bijoux"],["Watch & Shades","Montres & lunettes","Présentoir montres et lunettes"]] },
];
const main = document.querySelector("#main");
const sheet = document.querySelector("#sheet");
const assistant = document.querySelector("#assistant");
const announcer = document.querySelector("#announcer");
const view = { room:null, corner:null, mode:"showroom", selectedPhoto:null };
const remembered = new Map();
const previews = [];
let nextPhoto = 1;
const esc = value => String(value).replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
const roomFor = corner => rooms.find(r => r.corners.some(c => c[0] === corner));
const photosFor = corner => previews.filter(p => p.corner === corner);
const currentRoom = () => rooms.find(r => r.id === view.room);
const currentCorner = () => currentRoom()?.corners.find(c => c[0] === view.corner);
const zones = {
  wardrobe:[[8,16,23,60],[34,16,23,60],[60,16,25,60],[8,80,36,15],[50,80,35,15]],
  beauty:[[6,19,24,33],[33,74,35,21],[70,19,24,33],[7,61,23,33],[70,61,24,33]],
  sneaker:[[8,17,53,74],[67,17,26,74]],
  accessories:[[7,18,35,73],[46,42,22,49],[72,18,21,73]],
};
function ornaments(id) {
  // Stylised empty furniture, never product photos or fabricated user items.
  if (id === "wardrobe") return '<div class="ceiling-light"></div><div class="wall-inlay"></div>';
  if (id === "beauty") return '<div class="vanity-mirror"><span></span></div><div class="vanity-table"></div><div class="vanity-stool"></div><div class="vanity-light left"></div><div class="vanity-light right"></div>';
  if (id === "sneaker") return '<div class="wall-word">EVERY<br>DAY, A<br>NEW STEP.</div><div class="display-plinth"></div>';
  return '<div class="boutique-arch"></div><div class="boutique-lamp"></div>';
}
function furniture(id, index) {
  if (id === "wardrobe" && index < 3) return '<span class="furniture rail"><i></i><b></b><em></em></span>';
  if (id === "wardrobe") return '<span class="furniture folded-shelves"><i></i><i></i></span>';
  if (id === "beauty" && index === 1) return '<span class="furniture drawer"><i></i></span>';
  if (id === "beauty") return '<span class="furniture beauty-shelf"><i></i><i></i><b></b></span>';
  if (id === "sneaker") return '<span class="furniture niches"><i></i><i></i><i></i><i></i><i></i><i></i></span>';
  return '<span class="furniture showcase"><i></i><b></b></span>';
}
function sneakerPreviews(room) {
  if (room.id !== "sneaker") return "";
  return room.corners.map((corner, group) => photosFor(corner[0]).slice(0, group ? 2 : 6).map((photo, index) => {
    const x = group ? 72 : 13 + (index % 3) * 16.6;
    const y = group ? 25 + index * 31 : 25 + Math.floor(index / 3) * 31;
    return '<button class="stage-product' + (view.selectedPhoto === photo.id ? ' is-selected' : '') + '" data-photo="' + photo.id + '" style="left:' + x + '%;top:' + y + '%;width:' + (group ? 16 : 13) + '%;height:22%" aria-label="Ouvrir la photo locale ' + esc(photo.name) + ' — aperçu non classé"><img src="' + esc(photo.url) + '" alt=""><span>Aperçu local ↗</span></button>';
  }).join("")).join("");
}
function roomScene(room, interactive = false) {
  return '<div class="room-stage stage-' + room.id + (interactive ? ' interactive' : ' cover-stage') + '"' + (interactive ? ' role="group" aria-label="Showroom interactif : ' + room.name + '"' : ' aria-hidden="true"') + '><div class="room-floor"></div>' + ornaments(room.id) +
    room.corners.map((c,index) => {
      const [left,top,width,height] = zones[room.id][index];
      const style = 'left:' + left + '%;top:' + top + '%;width:' + width + '%;height:' + height + '%';
      const photo = photosFor(c[0])[0];
      const contents = furniture(room.id,index) + (photo && interactive && room.id !== "sneaker" ? '<img class="zone-photo" src="' + esc(photo.url) + '" alt=""><span class="photo-preview-label">Aperçu local</span>' : '') +
        '<span class="zone-label"><span>' + esc(c[1]) + '</span><b aria-hidden="true">↗</b></span>';
      return interactive ? '<button class="zone zone-' + index + (view.corner === c[0] ? ' selected' : '') + '" data-corner="' + esc(c[0]) + '" style="' + style + '" aria-label="Explorer ' + esc(c[1]) + ' — ' + esc(c[2]) + '" aria-pressed="' + (view.corner === c[0]) + '">' + contents + '</button>' :
        '<div class="zone zone-' + index + ' decor-zone" style="' + style + '">' + furniture(room.id,index) + '</div>';
    }).join("") + (interactive ? sneakerPreviews(room) : "") + '<span class="scene-caption">Décor illustratif · collections non connectées</span></div>';
}
function enterRoom(id, focus = true) {
  if (view.room) remembered.set(view.room, { corner:view.corner, mode:view.mode });
  view.room = id;
  const last = remembered.get(id);
  view.corner = last?.corner || null;
  view.mode = last?.mode || "showroom";
  render(focus ? "room-title" : null);
  window.scrollTo({ top:0, behavior:"instant" });
}
function selectCorner(corner, focus = true) {
  const r = roomFor(corner);
  if (!r) return;
  if (view.room && view.room !== r.id) remembered.set(view.room, { corner:view.corner, mode:view.mode });
  view.room = r.id;
  view.corner = corner;
  remembered.set(view.room, { corner, mode:view.mode });
  render(focus ? "collection-title" : null);
  announcer.textContent = "Collection " + currentCorner()[1] + " sélectionnée. Aperçu non connecté.";
}
function home() {
  if (view.room) remembered.set(view.room, { corner:view.corner, mode:view.mode });
  const origin = view.room;
  view.room = null; view.corner = null;
  render(origin ? "room-" + origin : "home-title");
}
function homeMarkup() {
  return '<section class="home-intro fade"><div><p class="eyebrow">A LITTLE SPACE. ALL YOUR OWN.</p><h1 id="home-title" tabindex="-1">Le style se vit.<br><em>Entrez chez vous.</em></h1><p>Quatre pièces. Vos essentiels. Une autre façon<br class="desktop-break"> de retrouver ce qui vous ressemble.</p></div><div class="intro-aside"><span class="intro-number">04</span><span>ROOMS TO<br>MAKE YOURS</span></div></section>' +
    '<section class="rooms" aria-label="Les quatre Fashion Rooms">' + rooms.map((r,i) =>
      '<button class="room-card room-card-' + r.id + '" id="room-' + r.id + '" data-room="' + r.id + '">' + roomScene(r) +
      '<div class="room-copy"><span class="room-index">0' + (i+1) + '</span><div><span class="eyebrow">' + r.note + '</span><h2>' + r.name + '</h2></div><span class="room-arrow" aria-hidden="true">↗</span></div><span class="room-enter">Explorer la pièce <span aria-hidden="true">→</span></span></button>').join("") + '</section>' +
    '<p class="design-note">MY FASHION ROOMS <span>·</span> Une étude de design interactive. Les décors sont illustratifs ; aucune donnée du dressing n’est chargée.</p>';
}
function productMarkup(photo) {
  return '<button class="product' + (view.selectedPhoto === photo.id ? ' is-selected' : '') + '" data-photo="' + photo.id + '"><span class="product-photo"><img loading="lazy" src="' + esc(photo.url) + '" alt="Photo locale d’aperçu"><span class="product-open" aria-hidden="true">↗</span></span><span class="product-copy"><strong>' + esc(photo.name) + '</strong><small>Aperçu local · non classé</small></span></button>';
}
function collectionMarkup(room) {
  const c = currentCorner();
  if (!c) return '<div class="collection-invitation"><span class="tiny-spark" aria-hidden="true">✧</span><div><h2>Où commence votre visite ?</h2><p>Ouvrez une zone du décor' + (view.mode === "gallery" ? ' ou une collection ci-dessus' : '') + '. Chaque espace a sa propre collection.</p></div></div>';
  const photos = photosFor(c[0]);
  return '<section class="collection-spotlight" aria-labelledby="collection-title"><div class="collection-heading"><div><span class="eyebrow">COLLECTION SPOTLIGHT</span><h2 id="collection-title" tabindex="-1">' + esc(c[1]) + '</h2></div><button class="quiet" data-action="clear-corner">Revoir toute la pièce <span aria-hidden="true">↗</span></button></div>' +
    (photos.length ? '<p class="preview-caption">Photos locales de démonstration · aucun article ni classement confirmé.</p><div class="product-gallery gallery-' + room.id + '">' + photos.map(productMarkup).join("") + '</div><button class="text-action" data-action="upload">Choisir d’autres photos d’aperçu <span aria-hidden="true">+</span></button>' :
      '<div class="smart-empty empty-' + room.id + '"><span class="empty-motif" aria-hidden="true">✧</span><div><h3>Une place vous attend.</h3><p>' + esc(c[1]) + ' prendrait vie avec vos pièces.<br>État vide illustratif — données non chargées.</p></div><button class="primary" data-action="add">Ajouter une pièce <span aria-hidden="true">+</span></button></div>') +
    '<button class="text-action arrangement-link" data-action="suggest">Découvrir le parcours de rangement <span aria-hidden="true">→</span></button></section>';
}
function roomMarkup(room) {
  return '<nav class="crumb" aria-label="Fil d’Ariane"><button class="text-action" data-action="home">← My Fashion Rooms</button><span aria-hidden="true">/</span><span>' + room.name + '</span></nav>' +
    '<header class="room-heading fade"><div><p class="eyebrow">' + room.short + '</p><h1 id="room-title" tabindex="-1">' + room.name + '</h1><p>' + room.subtitle + '</p></div><div class="view-switch" role="group" aria-label="Mode de présentation"><button data-mode="showroom" aria-pressed="' + (view.mode === "showroom") + '">Showroom</button><button data-mode="gallery" aria-pressed="' + (view.mode === "gallery") + '">Mode galerie</button></div></header>' +
    (view.mode === "showroom" ? '<div class="showroom-wrap fade">' + roomScene(room,true) + '<p class="stage-hint"><span aria-hidden="true">↖</span> Choisissez un portant, une étagère ou un présentoir. Toutes les zones sont accessibles au clavier.</p></div>' : '') +
    '<nav class="collection-nav" aria-label="Accès direct aux collections">' + room.corners.map(c => '<button data-corner="' + esc(c[0]) + '" aria-pressed="' + (view.corner === c[0]) + '">' + esc(c[1]) + '</button>').join("") + '</nav>' + collectionMarkup(room);
}
function updateUploadControls() {
  const c = currentCorner();
  document.querySelector("#photo").disabled = !c;
  document.querySelector("#clear").disabled = !previews.length;
  document.querySelector("#upload-context").textContent = c ? "Aperçus visuels pour " + c[1] + " — votre sélection ne crée aucun classement." : "Entrez dans une room et sélectionnez une collection.";
}
function render(focusId = null) {
  main.innerHTML = view.room ? roomMarkup(currentRoom()) : homeMarkup();
  updateUploadControls();
  document.querySelector("#aya").setAttribute("aria-label", "Ouvrir l’aperçu Aya" + (view.room ? " — " + currentRoom().name : ""));
  bindMain();
  if (focusId) requestAnimationFrame(() => document.getElementById(focusId)?.focus({ preventScroll:true }));
}
function bindMain() {
  main.querySelectorAll("[data-room]").forEach(b => b.onclick = () => enterRoom(b.dataset.room));
  main.querySelectorAll("[data-corner]").forEach(b => b.onclick = () => selectCorner(b.dataset.corner));
  main.querySelectorAll("[data-mode]").forEach(b => b.onclick = () => {
    view.mode = b.dataset.mode;
    remembered.set(view.room, {corner:view.corner, mode:view.mode});
    render();
    main.querySelector('[data-mode="' + view.mode + '"]').focus({preventScroll:true});
  });
  main.querySelectorAll("[data-photo]").forEach(b => b.onclick = () => openArticle(b.dataset.photo));
  main.querySelectorAll("[data-action]").forEach(b => b.onclick = () => {
    const action = b.dataset.action;
    if(action === "home") home();
    if(action === "clear-corner") { view.corner = null; render("room-title"); }
    if(action === "upload") openUpload();
    if(action === "add") openAdd();
    if(action === "suggest") openSuggestion();
  });
}
let sheetOrigin = null;
function openSheet(html) {
  if (!sheet.open) sheetOrigin = document.activeElement;
  assistant.close();
  document.querySelector("#sheet-content").innerHTML = html;
  if (!sheet.open) sheet.showModal();
  document.querySelector("#aya").hidden = true;
  sheet.querySelector(".dialog-close").focus();
}
sheet.addEventListener("close", () => {
  if (!assistant.open) {
    document.querySelector("#aya").hidden = false;
    if(sheetOrigin?.isConnected) sheetOrigin.focus({preventScroll:true});
  }
});
function openArticle(id) {
  const photo = previews.find(p => p.id === id);
  if(!photo) return;
  view.selectedPhoto = id;
  main.querySelectorAll("[data-photo]").forEach(button => button.classList.toggle("is-selected", button.dataset.photo === id));
  const label = roomFor(photo.corner).corners.find(c => c[0] === photo.corner)[1];
  openSheet('<div class="article-sheet"><div class="article-image"><img src="' + esc(photo.url) + '" alt="Photo locale d’aperçu"></div><div class="article-copy"><span class="eyebrow">APERÇU DE FICHE ARTICLE</span><h2 id="sheet-title">' + esc(photo.name) + '</h2><p class="article-subtitle">Votre photo, mise en lumière.</p><dl><div><dt>Catégorie</dt><dd>Non analysée</dd></div><div><dt>Couleur</dt><dd>Non analysée</dd></div><div><dt>Collection confirmée</dt><dd>Aucune</dd></div></dl><p class="disclaimer">Mise en scène dans ' + esc(label) + ' à votre demande. Ce n’est pas un classement enregistré.</p><button class="primary" id="arrange">Voir le rangement proposé ↗</button><div class="article-actions"><button id="similar">Find Similar</button><button id="ask">Ask My Stylist ✨</button><button id="edit">Edit</button><button id="remove">Remove</button></div><p id="article-feedback" role="status"></p><details><summary>Attributs & détails avancés</summary><p>La fiche finale réutilisera le Digital Garment Passport. Aucune image n’est analysée ici. Pas de rendu 3D individuel disponible.</p></details></div></div>');
  document.querySelector("#arrange").onclick = () => openSuggestion(id);
  document.querySelector("#similar").onclick = () => { document.querySelector("#article-feedback").textContent = "La recherche visuelle existante sera accessible ici. Elle n’est pas exécutée dans ce prototype."; };
  document.querySelector("#edit").onclick = () => { document.querySelector("#article-feedback").textContent = "La correction passera par les capacités BO1 existantes. Aucune modification n’est exécutée ici."; };
  document.querySelector("#remove").onclick = () => { document.querySelector("#article-feedback").textContent = "Le retrait exige la confirmation sécurisée existante. Aucune suppression, même locale, n’est exécutée ici."; };
  document.querySelector("#ask").onclick = () => { sheet.close(); openAssistant(); };
}
function openSuggestion(photoId = null) {
  const choices = rooms.map(r => '<optgroup label="' + r.name + '">' + r.corners.map(c => '<option value="' + esc(c[0]) + '"' + (view.corner === c[0] ? ' selected' : '') + '>' + esc(c[1]) + '</option>').join("") + '</optgroup>').join("");
  openSheet('<div class="arrangement-sheet"><span class="eyebrow">PARCOURS DE RANGEMENT · SIMULATION</span><h2 id="sheet-title">La bonne place,<br><em>c’est vous qui la choisissez.</em></h2><p>Aya proposera une collection après l’analyse d’un article enregistré. Aucune prédiction n’a été calculée ici.</p><label for="collection-choice">Choisir la collection de cet aperçu</label><select id="collection-choice">' + choices + '</select><aside class="radar-notice"><span aria-hidden="true">◎</span><div><strong>Vérification des articles similaires</strong><p>Duplicate Radar non exécuté. Les avertissements réels et leur acquittement resteront obligatoires dans BO1.</p></div></aside><label class="check-line"><input id="ack" type="checkbox"> Je comprends qu’il s’agit d’une simulation sans analyse ni enregistrement.</label><div class="actions"><button id="simulate" class="primary" disabled>Ranger ici · simuler l’aperçu</button><button id="refuse">Pas maintenant</button></div><p id="decision-feedback" role="status"></p><details><summary>Détails de l’analyse</summary><p>Top-2, similarités cosinus, ambiguïté et version seront lus depuis l’API. Aucun score n’est inventé dans cette maquette.</p><p>Les rooms ne changent pas les identifiants des quinze corners.</p></details></div>');
  const ack = document.querySelector("#ack"), simulate = document.querySelector("#simulate"), choice = document.querySelector("#collection-choice");
  ack.onchange = () => { simulate.disabled = !ack.checked; };
  choice.onchange = () => { ack.checked = false; simulate.disabled = true; };
  simulate.onclick = () => {
    if(!ack.checked || !roomFor(choice.value)) return;
    const value = choice.value;
    sheet.close();
    selectCorner(value);
    announcer.textContent = "Simulation terminée : navigation vers la collection choisie. Aucune photo déplacée, aucun classement enregistré.";
    document.querySelector("#upload-status").textContent = "Simulation : collection ouverte, sans sauvegarde ni classement. Les aperçus ne sont pas déplacés.";
  };
  document.querySelector("#refuse").onclick = () => {
    sheet.close();
    announcer.textContent = "Simulation refusée. Aucune photo retirée et aucune donnée modifiée.";
    if(photoId) requestAnimationFrame(() => main.querySelector('[data-photo="' + photoId + '"]')?.focus());
  };
}
function openAdd() {
  openSheet('<span class="eyebrow">AJOUT · APERÇU DU PARCOURS</span><h2 id="sheet-title">Une nouvelle pièce,<br>une nouvelle histoire.</h2><p>Après validation du design, ce bouton ouvrira le Scanner BO1 existant.</p><p class="disclaimer">Vous pouvez seulement choisir des photos pour voir le rendu du showroom. Elles ne seront ni ajoutées au dressing ni classées par CLIP.</p><button id="choose-preview" class="primary">Choisir des photos d’aperçu</button>');
  document.querySelector("#choose-preview").onclick = () => { sheet.close(); openUpload(); };
}
function openUpload() {
  const details = document.querySelector("#preview-details");
  details.open = true;
  details.scrollIntoView({block:"center", behavior:"instant"});
  document.querySelector("#photo").focus();
  document.querySelector("#photo").click();
}
function openAssistant() {
  sheet.close();
  document.querySelector("#assistant-context").textContent = view.room ? "Vous explorez " + currentRoom().name + ". Choisissez une collection pour y naviguer directement." : "Choisissez la pièce que vous souhaitez explorer.";
  const actions = document.querySelector("#assistant-actions");
  actions.innerHTML = view.room ? currentRoom().corners.map(c => '<button data-go="' + esc(c[0]) + '">' + esc(c[1]) + ' <span aria-hidden="true">↗</span></button>').join("") :
    rooms.map(r => '<button data-room-go="' + r.id + '">' + r.name + ' <span aria-hidden="true">↗</span></button>').join("");
  actions.querySelectorAll("[data-go]").forEach(b => b.onclick = () => { assistant.close(); selectCorner(b.dataset.go); });
  actions.querySelectorAll("[data-room-go]").forEach(b => b.onclick = () => { assistant.close(); enterRoom(b.dataset.roomGo); });
  assistant.showModal();
  document.querySelector("#aya").hidden = true;
}
assistant.addEventListener("close", () => { if(!sheet.open) document.querySelector("#aya").hidden = false; });
document.querySelectorAll("[data-close]").forEach(b => b.onclick = () => document.getElementById(b.dataset.close).close());
document.querySelector("#aya").onclick = openAssistant;
document.querySelector(".brand").onclick = e => { e.preventDefault(); home(); };
document.querySelector("#preview-guide").onclick = () => {
  openSheet('<span class="eyebrow">BIENVENUE DANS LA MAQUETTE</span><h2 id="sheet-title">Entrez. Explorez.<br>Faites comme chez vous.</h2><p>Ouvrez une room, puis cliquez sur un meuble ou utilisez Tab et Entrée. Le mode galerie propose les mêmes collections sans le décor.</p><p>Choisissez une photo locale pour essayer la mise en scène et la fiche article. Les simulations de rangement ne créent ni classification ni sauvegarde.</p><p class="disclaimer">Le décor est illustratif. Ce prototype est indépendant de BO1 et ne connaît aucun article confirmé.</p>');
};
document.querySelector("#photo").onchange = async e => {
  const corner = view.corner, files = [...e.target.files];
  if(!corner) return;
  let accepted = 0, refused = 0;
  for(const f of files) {
    if(previews.length >= 16 || !["image/png","image/jpeg","image/webp"].includes(f.type) || !f.size || f.size > 25*1024*1024) { refused++; continue; }
    const url = URL.createObjectURL(f);
    try {
      const image = new Image(); image.src = url; await image.decode();
      if(image.naturalWidth * image.naturalHeight > 40_000_000 || !image.naturalWidth) throw new Error("Image trop grande");
      previews.push({id:String(nextPhoto++),corner,name:f.name,url});
      accepted++;
    } catch { URL.revokeObjectURL(url); refused++; }
  }
  e.target.value = "";
  document.querySelector("#upload-status").textContent = accepted + " photo(s) en aperçu local, sans classement." + (refused ? " " + refused + " fichier(s) refusé(s) : image invalide, trop grande ou limite de 16 aperçus." : "");
  render(view.corner === corner ? "collection-title" : null);
};
document.querySelector("#clear").onclick = () => {
  for(const p of previews) URL.revokeObjectURL(p.url);
  previews.length = 0;
  view.selectedPhoto = null;
  document.querySelector("#upload-status").textContent = "Aperçus retirés. Aucune donnée du dressing modifiée.";
  render();
  document.querySelector("#preview-title").focus();
};
window.addEventListener("pagehide", () => previews.forEach(p => URL.revokeObjectURL(p.url)));
render();
