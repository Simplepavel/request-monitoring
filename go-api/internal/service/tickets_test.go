package service

import (
	"strings"
	"testing"
)

func TestBlockNumber(t *testing.T) {
	for _, block := range []int{101, 304, 904, 1005} {
		input := CreateTicketInput{DormitoryID: 1, PositionID: 1, BlockNumber: block, Description: "Течёт кран"}
		if _, err := validateAndNormalizeTicketInput(input); err != nil {
			t.Errorf("блок %d отклонён: %v", block, err)
		}
	}
	for _, block := range []int{-1, 0, 99, 100, 900, 1000} {
		input := CreateTicketInput{DormitoryID: 1, PositionID: 1, BlockNumber: block, Description: "Течёт кран"}
		if _, err := validateAndNormalizeTicketInput(input); err != ErrInvalidTicket {
			t.Errorf("для блока %d ожидалась ошибка, получили %v", block, err)
		}
	}
}

func TestTicketDescription(t *testing.T) {
	input := CreateTicketInput{DormitoryID: 1, PositionID: 1, BlockNumber: 511}
	input.Description = "  Течёт кран  "
	ticket, err := validateAndNormalizeTicketInput(input)
	if err != nil || ticket.Description != "Течёт кран" {
		t.Fatalf("описание %q, ошибка %v", ticket.Description, err)
	}

	input.Description = strings.Repeat("я", 5000)
	if _, err := validateAndNormalizeTicketInput(input); err != nil {
		t.Errorf("описание из 5000 букв отклонено: %v", err)
	}

	for _, description := range []string{"", "   ", strings.Repeat("я", 5001)} {
		input.Description = description
		if _, err := validateAndNormalizeTicketInput(input); err != ErrInvalidTicket {
			t.Errorf("ожидалась ошибка в описании, получили %v", err)
		}
	}
}
