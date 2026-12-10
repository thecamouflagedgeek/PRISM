import { useState } from "react";
import { Nav } from "../components/Nav";
import { api } from "../services/api";

export default function OTPPage({
  go,
  session,
  setSession,
  setError,
  lenderSession,
  setLenderSession,
}) {
  const [otp, setOtp] = useState("");
  const [loading, setLoading] = useState(false);

  const verifyOTP = async () => {
    if (!otp.trim() || loading) return;

    setLoading(true);

    try {
      // Determine whether this is borrower or lender flow
      const phoneNumber =
        lenderSession?.role === "lender"
          ? lenderSession.phone_number
          : session?.phone_number;

      if (!phoneNumber) {
        throw new Error(
          "Phone number not found. Please go back and try again."
        );
      }

      const data = await api.verifyOtp(phoneNumber, otp.trim(), lenderSession?.role === "lender" ? "lender" : "borrower");

      // ---------------------------------
      // LENDER FLOW
      // ---------------------------------
      if (lenderSession?.role === "lender") {
        const { enrollment: _lenderEnrollment, ...lenderRest } = lenderSession;
        setLenderSession({
          ...lenderRest,
          session_id: data.session_id,
        });

        go("lenderDashboard");
        return;
      }

      // ---------------------------------
      // BORROWER FLOW
      // ---------------------------------
      // Drop the enrolment secret before the session is kept in browser storage.
      const { enrollment: _enrollment, ...rest } = session;
      setSession({
        ...rest,
        session_id: data.session_id,
        application_id: data.application_id,
      });

      go(data.has_prior_assessments || (data.is_returning_user && data.has_recorded_consent) ? "dashboard" : "consent");

    } catch (err) {
      console.error(err);

      if (setError) {
        setError(err.message);
      }

      alert(err.message || "Code verification failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="dot-grid" style={{ minHeight: "100vh" }}>
      <Nav
        currentPage="login"
        onLogoClick={() => go("landing")}
      />

      <div
        style={{
          maxWidth: 600,
          margin: "0 auto",
          padding: "80px 40px",
        }}
      >
        <div
          style={{
            fontSize: 12,
            fontWeight: 600,
            color: "var(--orange)",
            textTransform: "uppercase",
            letterSpacing: "0.1em",
            marginBottom: 12,
          }}
        >
          Step 2 of 5
        </div>

        <h1
          className="display"
          style={{
            fontSize: 46,
            color: "var(--ink)",
            marginBottom: 14,
          }}
        >
          Enter your code
        </h1>

        <p
          style={{
            color: "var(--muted)",
            marginBottom: 35,
            lineHeight: 1.6,
          }}
        >
          {session?.otp_delivery_message || lenderSession?.otp_delivery_message || "Enter the 6-digit sign-in code."}
        </p>

        {session?.enrollment && lenderSession?.role !== "lender" && (
          <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 20, marginBottom: 28,
            display: "flex", gap: 20, alignItems: "center", flexWrap: "wrap" }}>
            <img src={session.enrollment.qr_svg_data_uri} alt="QR code to add PRISM to an authenticator app"
              width={180} height={180} style={{ background: "#fff", borderRadius: 8 }} />
            <div style={{ fontSize: 13, color: "var(--ink2)", lineHeight: 1.6, maxWidth: 300 }}>
              <strong>Set up your authenticator app (one time)</strong>
              <ol style={{ paddingLeft: 18, margin: "8px 0" }}>
                <li>Open an authenticator app (Aegis, FreeOTP, Google or Microsoft Authenticator).</li>
                <li>Scan this QR code, or type the key below.</li>
                <li>Enter the 6-digit code the app shows.</li>
              </ol>
              <div style={{ fontFamily: "monospace", wordBreak: "break-all", fontSize: 12 }}>
                Key: {session.enrollment.secret}
              </div>
            </div>
          </div>
        )}

        <label
          style={{
            fontSize: 13,
            fontWeight: 500,
            marginBottom: 8,
            display: "block",
          }}
        >
          6-digit code
        </label>

        <input
          className="input-field"
          value={otp}
          onChange={(e) => setOtp(e.target.value)}
          onKeyDown={(e) =>
            e.key === "Enter" && verifyOTP()
          }
          placeholder="123456"
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
        />

        <button
          className="btn-primary btn-orange"
          style={{
            marginTop: 25,
            padding: "14px 30px",
          }}
          disabled={!otp.trim() || loading}
          onClick={verifyOTP}
        >
          {loading ? "Verifying..." : "Verify →"}
        </button>
      </div>
    </div>
  );
}
