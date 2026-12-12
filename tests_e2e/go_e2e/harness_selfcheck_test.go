package go_e2e

import (
	"bytes"
	"crypto/ed25519"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"
)

const genesisHash = "0000000000000000000000000000000000000000000000000000000000000000"

type jwksResponse struct {
	Keys []jwkKey `json:"keys"`
}

type jwkKey struct {
	Kty string `json:"kty"`
	Use string `json:"use"`
	Alg string `json:"alg"`
	Kid string `json:"kid"`
	N   string `json:"n"`
	E   string `json:"e"`
}

type auditCanonicalInput struct {
	ID                string
	TenantID          string
	OccurredAt        string
	ActorID           string
	ActorType         string
	ActorIP           string
	Action            string
	ResourceType      string
	ResourceID        string
	ResourceNamespace string
	Decision          string
	TraceID           string
	PayloadBefore     []byte
	PayloadAfter      []byte
}

func digestCanonicalJSON(p []byte) string {
	if len(p) == 0 {
		return ""
	}
	var obj interface{}
	dec := json.NewDecoder(bytes.NewReader(p))
	dec.UseNumber()
	if err := dec.Decode(&obj); err == nil {
		if canon, mErr := json.Marshal(obj); mErr == nil {
			sum := sha256.Sum256(canon)
			return hex.EncodeToString(sum[:])
		}
	}
	sum := sha256.Sum256(p)
	return hex.EncodeToString(sum[:])
}

func computeCanonicalAuditHMAC(in auditCanonicalInput, prevHash string, key []byte) string {
	fields := []string{
		in.ID,
		in.TenantID,
		in.OccurredAt,
		in.ActorID,
		in.ActorType,
		in.ActorIP,
		in.Action,
		in.ResourceType,
		in.ResourceID,
		in.ResourceNamespace,
		in.Decision,
		in.TraceID,
		digestCanonicalJSON(in.PayloadBefore),
		digestCanonicalJSON(in.PayloadAfter),
	}
	var b strings.Builder
	for i, f := range fields {
		if i > 0 {
			b.WriteByte('|')
		}
		b.WriteString(fmt.Sprintf("%d:%s", len(f), f))
	}
	mac := hmac.New(sha256.New, key)
	mac.Write([]byte(b.String() + "|" + prevHash))
	return hex.EncodeToString(mac.Sum(nil))
}

func computeParamHash(params map[string]interface{}) string {
	if params == nil {
		params = map[string]interface{}{}
	}
	raw, _ := json.Marshal(params)
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:])
}

func canonicalInstructionBytes(planID, nodeID, capability, paramHash string, expiresUnix int64, nonce string) []byte {
	return []byte(fmt.Sprintf("%s|%s|%s|%s|%d|%s", planID, nodeID, capability, paramHash, expiresUnix, nonce))
}

func liveBaseURL(t *testing.T) string {
	t.Helper()
	if strings.TrimSpace(os.Getenv("FAFLOW_E2E_LIVE")) != "1" {
		t.Skip("[LIVE_SERVER_REQUIRED] Set FAFLOW_E2E_LIVE=1 to run live GOVERNANCE OS HTTP tests")
	}
	u := strings.TrimSpace(os.Getenv("GOVERNANCE_OS_URL"))
	if u == "" {
		u = "http://127.0.0.1:8080"
	}
	return strings.TrimRight(u, "/")
}

func doJSONRequest(t *testing.T, client *http.Client, method, url string, headers map[string]string, body interface{}) (int, []byte) {
	t.Helper()
	var reader io.Reader
	if body != nil {
		raw, err := json.Marshal(body)
		if err != nil {
			t.Fatalf("failed to marshal request body: %v", err)
		}
		reader = bytes.NewReader(raw)
	}
	req, err := http.NewRequest(method, url, reader)
	if err != nil {
		t.Fatalf("failed to build HTTP request: %v", err)
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("HTTP %s %s failed: %v", method, url, err)
	}
	defer resp.Body.Close()
	respBytes, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("failed to read HTTP response body: %v", err)
	}
	return resp.StatusCode, respBytes
}

func TestHarnessSelfcheckHTTPClientAndJWKS(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.Method == http.MethodGet && r.URL.Path == "/api/v1/auth/.well-known/jwks.json":
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(`{"keys":[{"kty":"RSA","use":"sig","alg":"RS256","kid":"selfcheck-k1","n":"abc123","e":"AQAB"}]}`))
		case r.Method == http.MethodPost && r.URL.Path == "/api/v1/audit/events":
			if r.Header.Get("X-Internal-Token") != "test-secret" {
				w.WriteHeader(http.StatusUnauthorized)
				return
			}
			w.WriteHeader(http.StatusCreated)
			_, _ = w.Write([]byte(`{"status":"RECORDED","event_id":"ev-1","hash":"` + strings.Repeat("a", 64) + `"}`))
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer srv.Close()

	client := &http.Client{Timeout: 5 * time.Second}

	code, body := doJSONRequest(t, client, http.MethodGet, srv.URL+"/api/v1/auth/.well-known/jwks.json", nil, nil)
	if code != http.StatusOK {
		t.Fatalf("expected 200 OK from JWKS, got %d", code)
	}
	var jwks jwksResponse
	if err := json.Unmarshal(body, &jwks); err != nil {
		t.Fatalf("invalid JWKS JSON: %v", err)
	}
	if len(jwks.Keys) != 1 || jwks.Keys[0].Kty != "RSA" || jwks.Keys[0].Alg != "RS256" || jwks.Keys[0].Kid != "selfcheck-k1" {
		t.Fatalf("unexpected JWKS payload: %+v", jwks)
	}

	unauthCode, _ := doJSONRequest(t, client, http.MethodPost, srv.URL+"/api/v1/audit/events", nil, map[string]string{"action": "TEST"})
	if unauthCode != http.StatusUnauthorized {
		t.Fatalf("expected 401 without internal token, got %d", unauthCode)
	}

	okCode, okBody := doJSONRequest(
		t,
		client,
		http.MethodPost,
		srv.URL+"/api/v1/audit/events",
		map[string]string{"X-Internal-Token": "test-secret"},
		map[string]string{"action": "EXAM_PUBLISH"},
	)
	if okCode != http.StatusCreated {
		t.Fatalf("expected 201 Created, got %d (%s)", okCode, string(okBody))
	}
}

func TestHarnessSelfcheckAuditHMACCannonicalVerification(t *testing.T) {
	key := []byte("go-e2e-audit-hmac-secret-32-byte")
	ev := auditCanonicalInput{
		ID:                "11111111-1111-4111-8111-111111111111",
		TenantID:          "22222222-2222-4222-8222-222222222222",
		OccurredAt:        "2026-11-26T10:15:00Z",
		ActorID:           "coe-01",
		ActorType:         "USER",
		ActorIP:           "192.168.1.10",
		Action:            "EXAM_GRADE_MODERATION",
		ResourceType:      "EXAM_SESSION_RESULT",
		ResourceID:        "33333333-3333-4333-8333-333333333333",
		ResourceNamespace: "erp.exam",
		Decision:          "ALLOW",
		TraceID:           "44444444-4444-4444-8444-444444444444",
		PayloadBefore:     []byte(`{"status":"DRAFT","score":72}`),
		PayloadAfter:      []byte(`{"status":"PUBLISHED","score":75}`),
	}

	h1 := computeCanonicalAuditHMAC(ev, genesisHash, key)
	if len(h1) != 64 {
		t.Fatalf("expected 64-char hex digest, got %d", len(h1))
	}

	// Reordered JSON keys must produce identical canonical digest
	evReordered := ev
	evReordered.PayloadAfter = []byte(`{ "score" : 75 , "status" : "PUBLISHED" }`)
	h2 := computeCanonicalAuditHMAC(evReordered, genesisHash, key)
	if h1 != h2 {
		t.Fatalf("canonical JSON digest mismatch across key orderings: %s vs %s", h1, h2)
	}

	// Tampered payload_after must invalidate HMAC
	evTampered := ev
	evTampered.PayloadAfter = []byte(`{"status":"PUBLISHED","score":99}`)
	if computeCanonicalAuditHMAC(evTampered, genesisHash, key) == h1 {
		t.Fatal("tampering payload_after did not change audit HMAC")
	}

	// Tampered actor_ip must invalidate HMAC
	evIPTampered := ev
	evIPTampered.ActorIP = "10.0.0.99"
	if computeCanonicalAuditHMAC(evIPTampered, genesisHash, key) == h1 {
		t.Fatal("tampering actor_ip did not change audit HMAC")
	}

	// Pipe delimiter-injection across adjacent fields must remain distinct under %d:%s framing
	evPipeA := ev
	evPipeA.ActorID = "alice|ADMIN"
	evPipeA.ActorType = "USER"
	evPipeB := ev
	evPipeB.ActorID = "alice"
	evPipeB.ActorType = "ADMIN|USER"
	if computeCanonicalAuditHMAC(evPipeA, genesisHash, key) == computeCanonicalAuditHMAC(evPipeB, genesisHash, key) {
		t.Fatal("length-prefixed canonical audit preimage failed to prevent pipe delimiter injection")
	}
}

func TestHarnessSelfcheckEd25519EnvelopeSignAndTamperRejection(t *testing.T) {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatalf("failed to generate ed25519 key: %v", err)
	}

	planID := "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
	nodeID := "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
	capability := "agent.ping"
	params := map[string]interface{}{"timeout_ms": 500}
	paramHash := computeParamHash(params)
	expUnix := time.Now().UTC().Add(5 * time.Minute).Unix()
	nonce := "nonce-unique-001"

	payload := canonicalInstructionBytes(planID, nodeID, capability, paramHash, expUnix, nonce)
	sig := ed25519.Sign(priv, payload)

	if !ed25519.Verify(pub, payload, sig) {
		t.Fatal("valid Ed25519 instruction signature failed verification")
	}

	// Tamper parameter -> parameter hash changes -> signature check fails
	tamperedParamHash := computeParamHash(map[string]interface{}{"timeout_ms": 9999})
	tamperedPayload := canonicalInstructionBytes(planID, nodeID, capability, tamperedParamHash, expUnix, nonce)
	if ed25519.Verify(pub, tamperedPayload, sig) {
		t.Fatal("tampered parameter payload unexpectedly passed Ed25519 verification")
	}

	// Wrong public key rejects signature
	otherPub, _, _ := ed25519.GenerateKey(rand.Reader)
	if ed25519.Verify(otherPub, payload, sig) {
		t.Fatal("wrong Ed25519 public key unexpectedly verified signature")
	}
}
