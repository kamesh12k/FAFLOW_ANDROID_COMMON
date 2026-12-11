package go_e2e

import (
	"encoding/json"
	"net/http"
	"os"
	"strings"
	"testing"
	"time"
)

func obtainDevBearerToken(t *testing.T, client *http.Client, baseURL, username, role, tenantID string) string {
	t.Helper()
	if envTok := strings.TrimSpace(os.Getenv("E2E_BEARER_TOKEN")); envTok != "" {
		return envTok
	}
	if tenantID == "" {
		tenantID = "00000000-0000-4000-8000-000000000001"
	}
	payload := map[string]interface{}{
		"username":  username,
		"role":      role,
		"tenant_id": tenantID,
	}
	code, body := doJSONRequest(t, client, http.MethodPost, baseURL+"/v1/auth/token", nil, payload)
	if code == http.StatusNotImplemented {
		t.Skip("[DEV_SIGNER_DISABLED] /v1/auth/token returned 501 and E2E_BEARER_TOKEN is unset")
	}
	if code != http.StatusOK {
		t.Fatalf("failed to obtain dev token from /v1/auth/token: status=%d body=%s", code, string(body))
	}
	var out struct {
		Token string `json:"token"`
	}
	if err := json.Unmarshal(body, &out); err != nil || out.Token == "" {
		t.Fatalf("invalid /v1/auth/token response: %s", string(body))
	}
	return out.Token
}

func TestLiveBridgeJWKS(t *testing.T) {
	baseURL := liveBaseURL(t)
	client := &http.Client{Timeout: 5 * time.Second}

	code, body := doJSONRequest(t, client, http.MethodGet, baseURL+"/api/v1/auth/.well-known/jwks.json", nil, nil)
	if code != http.StatusOK {
		t.Fatalf("GET /api/v1/auth/.well-known/jwks.json expected 200, got %d (%s)", code, string(body))
	}
	var jwks jwksResponse
	if err := json.Unmarshal(body, &jwks); err != nil {
		t.Fatalf("invalid JWKS JSON: %v", err)
	}
	if len(jwks.Keys) == 0 {
		t.Fatalf("expected non-empty JWKS keys array, got 0 keys")
	}
	for _, k := range jwks.Keys {
		if k.Kty != "RSA" || k.Alg != "RS256" || k.N == "" || k.E == "" {
			t.Fatalf("invalid RSA JWK entry: %+v", k)
		}
	}
}

func TestLiveBridgeSwitchRole(t *testing.T) {
	baseURL := liveBaseURL(t)
	client := &http.Client{Timeout: 5 * time.Second}

	// 1. Unauthenticated request must return 401
	code401, _ := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/auth/switch-role",
		nil,
		map[string]string{"target_role": "EXAM_SUPERINTENDENT"},
	)
	if code401 != http.StatusUnauthorized {
		t.Fatalf("expected 401 on missing Bearer token, got %d", code401)
	}

	token := obtainDevBearerToken(t, client, baseURL, "e2e-go-user-01@college.edu", "EXAM_SUPERINTENDENT", "00000000-0000-4000-8000-000000000001")
	authHdr := map[string]string{"Authorization": "Bearer " + token}

	// 2. Valid held role switch -> 200 OK
	code200, body200 := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/auth/switch-role",
		authHdr,
		map[string]string{"target_role": "EXAM_SUPERINTENDENT"},
	)
	if code200 != http.StatusOK {
		t.Fatalf("expected 200 on valid role switch, got %d (%s)", code200, string(body200))
	}
	var switchOut struct {
		Token      string `json:"token"`
		ActiveRole string `json:"active_role"`
	}
	if err := json.Unmarshal(body200, &switchOut); err != nil || switchOut.Token == "" || switchOut.ActiveRole != "EXAM_SUPERINTENDENT" {
		t.Fatalf("unexpected switch-role response: %s", string(body200))
	}

	// 3. Unheld role switch -> 403 Forbidden
	code403, body403 := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/auth/switch-role",
		authHdr,
		map[string]string{"target_role": "PRINCIPAL"},
	)
	if code403 != http.StatusForbidden {
		t.Fatalf("expected 403 on unheld role switch, got %d (%s)", code403, string(body403))
	}
}

func TestLiveBridgeAuditEventsIngest(t *testing.T) {
	baseURL := liveBaseURL(t)
	client := &http.Client{Timeout: 5 * time.Second}
	internalTok := strings.TrimSpace(os.Getenv("E2E_INTERNAL_TOKEN"))
	if internalTok == "" {
		internalTok = "dev-internal-token"
	}

	// 1. Missing auth -> 401
	code401, _ := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/audit/events",
		nil,
		map[string]interface{}{
			"tenant_id":     "00000000-0000-4000-8000-000000000001",
			"action":        "EXAM_RESULTS_PUBLISH",
			"resource_type": "EXAM_SESSION_RESULT",
		},
	)
	if code401 != http.StatusUnauthorized {
		t.Fatalf("expected 401 without internal token/JWT, got %d", code401)
	}

	// 2. Missing action -> 400
	code400, _ := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/audit/events",
		map[string]string{"X-Internal-Token": internalTok},
		map[string]interface{}{
			"tenant_id":     "00000000-0000-4000-8000-000000000001",
			"resource_type": "EXAM_SESSION_RESULT",
		},
	)
	if code400 != http.StatusBadRequest {
		t.Fatalf("expected 400 when action is missing, got %d", code400)
	}

	// 3. Valid audit event -> 201 Created
	code201, body201 := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/audit/events",
		map[string]string{"X-Internal-Token": internalTok},
		map[string]interface{}{
			"tenant_id":      "00000000-0000-4000-8000-000000000001",
			"actor_id":       "coe-e2e-01",
			"actor_type":     "USER",
			"action":         "EXAM_RESULTS_PUBLISH",
			"resource_type":  "EXAM_SESSION_RESULT",
			"payload_before": map[string]string{"status": "DRAFT"},
			"payload_after":  map[string]string{"status": "PUBLISHED"},
		},
	)
	if code201 != http.StatusCreated {
		t.Fatalf("expected 201 Created on audit event ingest, got %d (%s)", code201, string(body201))
	}
	var out struct {
		Status  string `json:"status"`
		EventID string `json:"event_id"`
		Hash    string `json:"hash"`
	}
	if err := json.Unmarshal(body201, &out); err != nil || out.Status != "RECORDED" || len(out.Hash) != 64 {
		t.Fatalf("unexpected audit event response: %s", string(body201))
	}
}

func TestLiveBridgeGovernanceApprovals(t *testing.T) {
	baseURL := liveBaseURL(t)
	client := &http.Client{Timeout: 5 * time.Second}

	proposerTok := obtainDevBearerToken(t, client, baseURL, "e2e-go-proposer@college.edu", "PlatformAdmin", "00000000-0000-4000-8000-000000000001")
	proposerHdr := map[string]string{"Authorization": "Bearer " + proposerTok}

	// 1. Propose high-risk operation -> 201 or 202
	createCode, createBody := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/governance/approvals",
		proposerHdr,
		map[string]interface{}{
			"operation_type": "EXAM_RESULT_PUBLISH",
			"resource_kind":  "EXAM_SESSION",
			"action":         "PUBLISH",
			"risk_tier":      "Tier 3",
			"justification":  "E2E quorum verification",
			"parameters":     map[string]string{"session": "NOV-2026"},
		},
	)
	if createCode != http.StatusCreated && createCode != http.StatusAccepted {
		t.Fatalf("expected 201/202 on approval creation, got %d (%s)", createCode, string(createBody))
	}
	var created struct {
		ID             string `json:"id"`
		ApprovalStatus string `json:"approval_status"`
	}
	if err := json.Unmarshal(createBody, &created); err != nil || created.ID == "" {
		t.Fatalf("invalid approval create response: %s", string(createBody))
	}

	// 2. List approvals -> 200 OK
	listCode, _ := doJSONRequest(t, client, http.MethodGet, baseURL+"/api/v1/governance/approvals", proposerHdr, nil)
	if listCode != http.StatusOK {
		t.Fatalf("expected 200 on GET /api/v1/governance/approvals, got %d", listCode)
	}

	// 3. Proposer self-approving must be forbidden -> 403
	selfCode, selfBody := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/api/v1/governance/approvals/"+created.ID+"/approve",
		proposerHdr,
		map[string]string{},
	)
	if selfCode != http.StatusForbidden {
		t.Fatalf("expected 403 on self-approval, got %d (%s)", selfCode, string(selfBody))
	}
}
