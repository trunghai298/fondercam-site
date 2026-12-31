const form = document.querySelector("#ask");
const done = document.querySelector("#done");
const send = form.querySelector("button");
const problems = [...form.querySelectorAll(".problem")];

const show = name => problems.forEach(p => { p.hidden = p.dataset.problem !== name; });

form.addEventListener("submit", async event => {
  event.preventDefault();
  show(null);
  send.disabled = true;
  try {
    const answer = await fetch(form.action, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: form.email.value }) });
    if (!answer.ok) return show({ 400: "email", 410: "gone", 429: "busy" }[answer.status] ?? "failed");
    const { code } = await answer.json();
    done.querySelector("output").textContent = code;
    done.querySelector(".btn").href = `https://apps.apple.com/redeem?ctx=offercodes&id=6852053869&code=${encodeURIComponent(code)}`;
    form.hidden = true;
    done.hidden = false;
    done.querySelector("h2").focus();
  } catch {
    show("failed");
  } finally {
    send.disabled = false;
  }
});

const copy = done.querySelector("button");
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(done.querySelector("output").textContent);
    copy.textContent = copy.dataset.copied;
  } catch {
    // Some in-app browsers block copying: select the code so it can be copied by hand.
    getSelection().selectAllChildren(done.querySelector("output"));
  }
});
