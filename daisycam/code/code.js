const form = document.querySelector("#ask");
const done = document.querySelector("#done");
const link = done.querySelector(".mine a");
const send = form.querySelector("button");
const problems = [...form.querySelectorAll(".problem")];

// Google Analytics events, sent only after the visitor says OK (home/consent.js). Never the email or the code.
const track = (name, params) => window.FonderConsent?.track(name, params);

const show = name => problems.forEach(p => { p.hidden = p.dataset.problem !== name; });

const fail = reason => { show(reason); track("code_error", { reason }); };

form.addEventListener("submit", async event => {
  event.preventDefault();
  show(null);
  send.disabled = true;
  track("code_request");
  try {
    const answer = await fetch(form.action, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: form.email.value }) });
    if (!answer.ok) return fail({ 400: "email", 410: "gone", 429: "busy" }[answer.status] ?? "failed");
    const { code } = await answer.json();
    // The app has no field for a code, so people get the link that carries it.
    link.href = link.textContent = done.querySelector(".btn").href = `https://apps.apple.com/redeem?ctx=offercodes&id=6852053869&code=${encodeURIComponent(code)}`;
    form.hidden = true;
    done.hidden = false;
    done.querySelector("h2").focus();
    track("code_shown");
  } catch {
    fail("failed");
  } finally {
    send.disabled = false;
  }
});

const copy = done.querySelector("button");
copy.addEventListener("click", async () => {
  track("code_copy");
  try {
    await navigator.clipboard.writeText(link.href);
    copy.textContent = copy.dataset.copied;
  } catch {
    // Some in-app browsers block copying: select the link so it can be copied by hand.
    getSelection().selectAllChildren(link);
  }
});

// Google's own link tracking would send the whole address, code included, so it must not see these clicks.
for (const [el, from] of [[link, "link"], [done.querySelector(".btn"), "button"]]) {
  for (const type of ["click", "auxclick"]) el.addEventListener(type, event => { event.stopPropagation(); track("code_redeem_click", { from }); });
}
done.querySelector(".steps a").addEventListener("click", () => track("code_install_click"));
