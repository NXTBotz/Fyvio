import React, {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";

// Google reCAPTCHA v2 ("I'm not a robot" checkbox), rendered explicitly.
// The Google script is only loaded when this component is shown (the login
// page), not on every page of the site.
const SCRIPT_SRC =
  "https://www.google.com/recaptcha/api.js?render=explicit&onload=__fyvioRecaptchaReady";

let scriptPromise = null;

function loadRecaptcha() {
  if (window.grecaptcha && window.grecaptcha.render) {
    return Promise.resolve(window.grecaptcha);
  }
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      window.__fyvioRecaptchaReady = () => resolve(window.grecaptcha);
      const script = document.createElement("script");
      script.src = SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      script.onerror = () => {
        scriptPromise = null; // allow a retry on the next mount
        reject(new Error("Failed to load reCAPTCHA"));
      };
      document.head.appendChild(script);
    });
  }
  return scriptPromise;
}

/**
 * Props:
 *  - siteKey:  reCAPTCHA v2 *site* key (public)
 *  - onChange: called with the token when solved, and with "" when it
 *              expires, errors, is reset or the component unmounts
 * Ref:
 *  - ref.current.reset(): clear the widget. A token can be verified only once,
 *    so call this after every login attempt, successful or not.
 */
const Recaptcha = forwardRef(function Recaptcha(
  { siteKey, onChange, theme = "dark" },
  ref
) {
  const containerRef = useRef(null);
  const widgetIdRef = useRef(null);
  const onChangeRef = useRef(onChange);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useImperativeHandle(
    ref,
    () => ({
      reset() {
        if (widgetIdRef.current !== null && window.grecaptcha) {
          window.grecaptcha.reset(widgetIdRef.current);
        }
        onChangeRef.current?.("");
      },
    }),
    []
  );

  useEffect(() => {
    if (!siteKey) return undefined;
    let cancelled = false;
    setLoadError(false);

    loadRecaptcha()
      .then((grecaptcha) => {
        // `cancelled` also covers React StrictMode's mount/unmount/mount.
        if (cancelled || !containerRef.current) return;
        containerRef.current.innerHTML = ""; // never render twice into one node
        widgetIdRef.current = grecaptcha.render(containerRef.current, {
          sitekey: siteKey,
          theme,
          callback: (token) => onChangeRef.current?.(token),
          "expired-callback": () => onChangeRef.current?.(""),
          "error-callback": () => onChangeRef.current?.(""),
        });
      })
      .catch(() => {
        if (!cancelled) setLoadError(true);
      });

    return () => {
      cancelled = true;
      widgetIdRef.current = null;
      onChangeRef.current?.("");
    };
  }, [siteKey, theme]);

  return (
    <div className="flex flex-col items-center gap-2">
      <div ref={containerRef} />
      {loadError && (
        <p className="text-xs text-danger text-center">
          Couldn&apos;t load the captcha. Check your connection or ad-blocker
          and reload the page.
        </p>
      )}
    </div>
  );
});

export default Recaptcha;
