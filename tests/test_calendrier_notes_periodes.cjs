// À lancer par Cécile : fonctions réelles du calendrier, notes fictives, sans navigateur ni réseau.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../templates/espace_personnel/_calendrier_interactions.js'), 'utf8');
function extraire(nom) {
  const debut = source.indexOf('function ' + nom + '(');
  assert.notEqual(debut, -1);
  const fin = source.indexOf('\nfunction ', debut + 1);
  return source.slice(debut, fin < 0 ? undefined : fin);
}
function preparer(notes, visible = true) {
  const contexte = vm.createContext({
    calData: {notes}, checked: () => visible, localKey: () => '2027-02-20',
    escapeCal: s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'),
  });
  vm.runInContext(['noteConcerneDate', 'periodeNote', 'rubansJournalSemaine'].map(extraire).join('\n'), contexte);
  return contexte.rubansJournalSemaine;
}
const semaine = debut => Array.from({length:7}, (_,i) => ({date: '2027-02-' + String(debut+i).padStart(2,'0')}));
const maroc = {id: 42, date:'2027-02-01', debut_periode:'2027-02-01', fin_periode:'2027-02-14', est_periode:true, texte:'Maroc', url:'/journal?entree=42'};
test('Une seule bande par semaine, même note sur les deux semaines', () => {
  const rubans = preparer([maroc]);
  for (const debut of [1,8]) {
    const r = rubans(semaine(debut));
    assert.equal(r.lignes, 1);
    assert.equal((r.html.match(/data-note-periode=/g)||[]).length, 1);
    assert.match(r.html, /grid-column:1 \/ 8/);
    assert.match(r.html, /entree=42/);
  }
  assert.match(rubans(semaine(1)).html, /continues-after/);
  assert.match(rubans(semaine(8)).html, /continues-before/);
});
test('Deux périodes superposées ont des lignes séparées au-dessus des transits', () => {
  const r = preparer([maroc, {...maroc,id:43,texte:'Autre période'}])(semaine(1), 3);
  assert.equal(r.lignes, 2);
  assert.match(r.html, /--band-lane:3/);
  assert.match(r.html, /--band-lane:4/);
});
test('Les notes de journée et les périodes hors semaine ne deviennent pas des rubans', () => {
  const r = preparer([{...maroc,est_periode:false}, {...maroc,debut_periode:'2027-03-01',fin_periode:'2027-03-04'}])(semaine(1));
  assert.equal(r.html, '');
});
test('Filtre Journal désactivé : aucun ruban', () => {
  assert.equal(preparer([maroc], false)(semaine(1)).html, '');
});
test('Période ouverte et titre échappé', () => {
  const r = preparer([{...maroc,fin_periode:null,texte:'<Maroc>'}])(semaine(15));
  assert.match(r.html, /grid-column:1 \/ 7/);
  assert.match(r.html, /&lt;Maroc&gt;/);
  assert.doesNotMatch(r.html, /<Maroc>/);
});
