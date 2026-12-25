/** Student still needs the free-week step (not subscribed, trial not started). */
export function needsTrialActivation(user) {
  if (!user || user.role !== "student") return false;
  if (user.has_active_subscription) return false;
  if (user.billing?.trial_active) return false;
  if (user.billing?.trial_started_at || user.billing?.trial_ended) return false;
  return true;
}

export function postAuthPath(user) {
  return needsTrialActivation(user) ? "/activate" : "/";
}
