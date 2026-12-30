// Injected into a temporary CI copy only.
(async () => {
  async function until(predicate) {
    for (let attempt = 0; attempt < 200; attempt++) {
      if (predicate()) return;
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw new Error("Mobile UI did not reach expected state");
  }
  await until(() => document.querySelector(".launch .outline"));
  document.querySelector(".launch .outline").click();
  await until(() => document.querySelectorAll("article").length === 6);
  document.querySelector(".rail nav button").click();
  await until(() => Array.from(document.querySelectorAll(".overview b"), el => el.textContent).join() === "1,6,0,0");
  if (document.body.scrollWidth > innerWidth) throw new Error("Horizontal overflow");
  await fetch("/probe.js?passed");
})();
