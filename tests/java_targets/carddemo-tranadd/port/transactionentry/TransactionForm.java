package com.gitgalaxy.modernized.transactionentry;

/** The transaction as it stands on the screen, every field at its full width. */
public record TransactionForm(String type, String category, String source, String description, String amount,
        String originated, String processed, String merchantId, String merchantName, String merchantCity,
        String merchantZip) { }
