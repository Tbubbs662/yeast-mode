// Live OG/FG/ABV/IBU/colour estimates on the recipe form.
//
// Markup contract (see recipe_form.html):
//   <form data-estimate-url="...">  where to POST the form's current values
//   [data-estimates]                element whose contents the response replaces
//
// Typing waits for a 400 ms pause before asking the server; removing an
// ingredient row updates right away. Only the latest response is shown, and
// a failed request leaves the current estimates in place.

(function () {
    const form = document.querySelector('form[data-estimate-url]');
    if (!form) return;
    const target = form.querySelector('[data-estimates]');
    const DELAY_MS = 400;
    let timer = null;
    let latest = 0;

    function update() {
        clearTimeout(timer);
        const request = ++latest;
        fetch(form.dataset.estimateUrl, { method: 'POST', body: new FormData(form) })
            .then(function (response) {
                // A redirect means the session expired: don't swap the login page in.
                if (!response.ok || response.redirected) throw new Error(`Estimate request failed: ${response.status}`);
                return response.text();
            })
            .then(function (html) {
                if (request === latest) target.innerHTML = html;
            })
            .catch(function () {});
    }

    function scheduleUpdate() {
        clearTimeout(timer);
        timer = setTimeout(update, DELAY_MS);
    }

    form.addEventListener('input', scheduleUpdate);
    form.addEventListener('change', scheduleUpdate);

    // formsets.js ticks the row's DELETE box in its own click handler on the
    // section, which runs before this one on the form as the click bubbles up.
    form.addEventListener('click', function (event) {
        if (event.target.closest('[data-formset-remove]')) update();
    });
})();
