import { useEffect, useState } from "react";
import { api } from "../services/api";

// Which sign-in method the backend is configured for (authenticator app, e-mail or SMS).
export function useSignInMethod() {
  const [method, setMethod] = useState(null);
  useEffect(() => {
    let cancelled = false;
    api.signInMethod().then(value => { if (!cancelled) setMethod(value); }).catch(() => {});
    return () => { cancelled = true; };
  }, []);
  return method;
}

export function signInHint(method, role = "borrower") {
  if (!method) return "";
  if (method.channel === "authenticator") {
    return role === "lender"
      ? "You will enter the 6-digit code from the authenticator app your administrator set up for you."
      : "You will enter a 6-digit code from an authenticator app (for example Aegis, FreeOTP or Google Authenticator). The first time, you will scan a QR code.";
  }
  if (method.channel === "email") {
    return role === "lender"
      ? "A 6-digit code will be sent to the e-mail address registered for your account."
      : "A 6-digit code will be sent by e-mail. The first time, enter the e-mail address to use.";
  }
  return "A 6-digit code will be sent to this number by SMS.";
}
