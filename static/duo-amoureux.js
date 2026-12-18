(() => {
    const form = document.getElementById('duo-form');
    const errorBox = document.getElementById('payment-error');
    const keys = ['nom', 'gender', 'date_naissance', 'heure_naissance', 'lieu_naissance', 'lat', 'lon', 'tzid'];
    function showError(message) { errorBox.textContent = message; errorBox.hidden = false; }
    function prepare() {
        if (!form.reportValidity()) throw new Error('Complète les informations et confirme le consentement.');
        let accord = form.querySelector('input[name="duo_consentement"]');
        if (!accord) { accord = document.createElement('input'); accord.type = 'hidden'; accord.name = 'duo_consentement'; form.appendChild(accord); }
        accord.value = form.querySelector('input[name="consentement"]')?.checked ? 'on' : '';
        const profiles = [0, 1].map(i => Object.fromEntries(keys.map(key => [key, document.getElementById(`p${i}_${key}`).value.trim()])));
        if (profiles.some(p => !p.lat || !p.lon || !p.tzid)) throw new Error('Sélectionne la ville de chaque personne dans les suggestions.');
        for (const key of keys) document.getElementById('principal-' + key).value = profiles[0][key];
        document.getElementById('duo-profils').value = JSON.stringify(profiles);
        return {
            items: [{key: 'profil_amoureux_duo', quantity: 1}],
            userInfo: {
                nom: profiles[0].nom, email: document.getElementById('email').value.trim(), gender: profiles[0].gender,
                birthDate: profiles[0].date_naissance, birthTime: profiles[0].heure_naissance,
                birthPlace: profiles[0].lieu_naissance, lat: profiles[0].lat, lon: profiles[0].lon,
                tzid: profiles[0].tzid, consentement: true, duoConsent: true, duoProfiles: profiles
            }
        };
    }
    form.addEventListener('submit', event => {
        try { prepare(); errorBox.hidden = true; form.querySelector('button').disabled = true; }
        catch (error) { event.preventDefault(); showError(error.message); }
    });
    for (const i of [0, 1]) {
        const prefix = `p${i}_`, input = document.getElementById(prefix + 'lieu_naissance');
        const list = document.getElementById(prefix + 'villes');
        let results = [], timer, revision = 0;
        function select() {
            const city = results.find(city => city.label === input.value.trim());
            if (!city) return false;
            for (const key of ['lat', 'lon', 'tzid']) document.getElementById(prefix + key).value = city[key] ?? '';
            return true;
        }
        input.addEventListener('input', () => {
            clearTimeout(timer);
            const current = ++revision;
            if (select()) return;
            for (const key of ['lat', 'lon', 'tzid']) document.getElementById(prefix + key).value = '';
            results = []; list.replaceChildren();
            const query = input.value.trim();
            if (query.length < 2) return;
            timer = setTimeout(async () => {
                try {
                    const response = await fetch('/api/geocode?q=' + encodeURIComponent(query));
                    if (!response.ok) return;
                    const data = await response.json();
                    if (current !== revision || input.value.trim() !== query) return;
                    results = data.results || [];
                    list.replaceChildren(...results.map(city => {
                        const option = document.createElement('option'); option.value = city.label; return option;
                    }));
                    select();
                } catch (_) { showError('La recherche de ville est indisponible. Réessaie dans un instant.'); }
            }, 300);
        });
        input.addEventListener('change', select); input.addEventListener('blur', select);
    }
    if (window.paypal?.Buttons) {
        paypal.Buttons({
            style: {layout: 'vertical', shape: 'pill', label: 'paypal', tagline: false},
            onClick: (_data, actions) => {
                try { prepare(); errorBox.hidden = true; return actions.resolve(); }
                catch (error) { showError(error.message); return actions.reject(); }
            },
            createOrder: async () => {
                const response = await fetch('/payments/create-order', {
                    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(prepare())
                });
                const data = await response.json();
                if (!response.ok || !data.id) throw new Error('Création PayPal indisponible.');
                return data.id;
            },
            onApprove: async data => {
                const response = await fetch('/payments/capture-order', {
                    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({orderID: data.orderID})
                });
                if (!response.ok) throw new Error('La confirmation du paiement a échoué.');
                window.location.href = '/paiement-effectue?provider=paypal';
            },
            onError: () => showError('Paiement PayPal indisponible. Si tu as déjà été débité(e), contacte-nous avant de recommencer.')
        }).render('#paypal-button-container').catch(() => showError('PayPal est indisponible. Tu peux payer par carte.'));
    }
})();
