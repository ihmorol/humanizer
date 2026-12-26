import { describe, expect, test } from "vitest";
import { inAppName } from "@/lib/in-app";
import { mailLink } from "@/lib/site";

// Google refuses its sign-in inside these windows (403: disallowed_useragent).
describe("a window inside another app", () => {
  const ANDROID = "Mozilla/5.0 (Linux; Android 14; SM-A155F Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/141.0.0.0 Mobile Safari/537.36";
  const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/22B83";

  test("is known by its name", () => {
    expect(inAppName(`${ANDROID} [FB_IAB/FB4A;FBAV/540.0.0.1;]`)).toBe("Facebook");
    expect(inAppName(`${IPHONE} [FBAN/FBIOS;FBAV/540.0.0.1;FBBV/1;]`)).toBe("Facebook");
    expect(inAppName(`${ANDROID} [FB_IAB/Orca-Android;FBAV/480.0.0.1;]`)).toBe("Messenger");
    expect(inAppName(`${ANDROID} [FB_IAB/MESSENGER;FBAV/480.0.0.1;]`)).toBe("Messenger");
    expect(inAppName(`${IPHONE} [FBAN/MessengerForiOS;FBAV/480.0.0.1;]`)).toBe("Messenger");
    expect(inAppName(`${IPHONE} Instagram 360.0.0.1 (iPhone15,2; iOS 18_1)`)).toBe("Instagram");
    expect(inAppName(`${ANDROID} LinkedInApp/4.1`)).toBe("LinkedIn");
  });

  test("of an app we don't know is still one", () => {
    expect(inAppName(ANDROID)).toBe("this app");
    expect(inAppName(IPHONE)).toBe("this app");
  });

  test("a real browser is none", () => {
    for (const ua of [
      "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36",
      "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
      "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/141.0.0.0 Mobile/15E148 Safari/604.1",
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0",
      "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
      "",
    ]) {
      expect(inAppName(ua), ua).toBeNull();
    }
  });
});

test("the link to write to us carries the order code, and nothing else", () => {
  expect(mailLink("help@example.com", "Order A1B2C3D4")).toBe("mailto:help@example.com?subject=Order%20A1B2C3D4");
  expect(mailLink("help@example.com")).toBe("mailto:help@example.com");
  expect(mailLink("", "Order A1B2C3D4")).toBeNull(); // no address yet: the page links to /contact
});
