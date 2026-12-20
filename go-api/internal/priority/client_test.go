package priority

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestClassify(t *testing.T) {
	ticket := Request{Position: "plumber", Title: "Протечка", Description: "Заливает пол"}
	for _, test := range []struct {
		name   string
		status int
		body   string
		want   int
	}{
		{"аварийная заявка", 200, `{"priority":1}`, 1},
		{"приоритет вне шкалы", 200, `{"priority":5}`, 0},
		{"ошибка сервиса", 502, `{"error":"сервис недоступен"}`, 0},
	} {
		t.Run(test.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				var got Request
				if r.Method != "POST" || json.NewDecoder(r.Body).Decode(&got) != nil || got != ticket {
					t.Errorf("неверный запрос: %s %+v", r.Method, got)
				}
				w.WriteHeader(test.status)
				fmt.Fprint(w, test.body)
			}))
			defer server.Close()

			client, err := NewHTTPClient(server.URL)
			if err != nil {
				t.Fatal(err)
			}
			result, err := client.Classify(t.Context(), ticket)
			if test.want == 0 {
				if !errors.Is(err, ErrUnavailable) {
					t.Errorf("ожидали ErrUnavailable, получили %v", err)
				}
			} else if err != nil || result.Priority != test.want {
				t.Errorf("ожидали %d, получили %d, ошибка %v", test.want, result.Priority, err)
			}
		})
	}
}
