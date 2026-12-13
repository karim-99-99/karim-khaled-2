import { Link } from "react-router-dom";
import { needsTrialActivation } from "../auth/postAuth";
import { useAuth } from "../auth/AuthContext";
import "../styles/activate-trial.css";

export default function TrialActivateBanner() {
  const { user } = useAuth();
  if (!needsTrialActivation(user)) return null;
  return (
    <div className="trial-cta">
      <p>فعّل أسبوعك المجاني عشان تفتح المهام والجدول والحصص المباشرة.</p>
      <Link to="/activate">فعّل الأسبوع المجاني</Link>
    </div>
  );
}
