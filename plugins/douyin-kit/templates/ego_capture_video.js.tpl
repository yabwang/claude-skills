const fs = await import("node:fs");

const TASK_NAME = __TASK_NAME__;
const VIDEO_ID = __VIDEO_ID__;
const VIDEO_URL = __VIDEO_URL__;
const PUBLISH_MARKER = __PUBLISH_MARKER__;
const OUTPUT_PATH = __OUTPUT_PATH__;

let task;
let result;

try {
  task = await createTaskSpace(TASK_NAME);
  const page = task.page("p1");
  await page.goto(VIDEO_URL);

  try {
    await page.waitForFunction(
      (marker) => {
        const t = document.body ? document.body.innerText : "";
        return t.includes(marker);
      },
      PUBLISH_MARKER,
      { timeout: 25000 },
    );
  } catch (e) {}

  await page.cdp("Network.enable");
  await page.events();
  await page.reload();

  let detail = null;
  let detailError = "";
  for (let i = 0; i < 45 && !detail; i++) {
    await new Promise((resolve) => setTimeout(resolve, 300));
    const events = await page.events();
    for (const ev of events) {
      if (ev.method !== "Network.responseReceived") continue;
      const url = ev.params.response.url || "";
      if (
        url.includes("/aweme/v1/web/aweme/detail/") &&
        url.includes("aweme_id=" + VIDEO_ID) &&
        ev.params.response.mimeType === "application/json"
      ) {
        try {
          const body = await page.cdp("Network.getResponseBody", {
            requestId: ev.params.requestId,
          });
          const text = body.base64Encoded
            ? Buffer.from(body.body, "base64").toString("utf8")
            : body.body;
          if (text.trim().startsWith("{")) {
            const parsed = JSON.parse(text);
            if (parsed && parsed.aweme_detail) {
              detail = parsed.aweme_detail;
              break;
            }
          }
        } catch (err) {
          detailError = String(err && err.message ? err.message : err);
        }
      }
    }
  }

  try {
    await page.waitForFunction(
      (marker) => {
        const t = document.body ? document.body.innerText : "";
        return t.includes(marker);
      },
      PUBLISH_MARKER,
      { timeout: 15000 },
    );
  } catch (e) {}

  const pageData = await page.evaluate(() => ({
    title: document.title,
    url: location.href,
    text: document.body ? document.body.innerText : "",
  }));

  if (detail) {
    result = { ok: true, detail, page: pageData };
  } else {
    result = {
      ok: false,
      error: "detail_not_captured",
      detail_error: detailError,
      page: pageData,
    };
  }
} catch (err) {
  result = {
    ok: false,
    error: String(err && err.message ? err.message : err),
    detail_error: "",
  };
} finally {
  if (task) {
    try {
      await task.finish({ keep: [] });
    } catch (err) {}
  }
  fs.writeFileSync(OUTPUT_PATH, JSON.stringify(result));
}
