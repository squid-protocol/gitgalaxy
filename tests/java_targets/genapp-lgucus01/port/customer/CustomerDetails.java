package com.gitgalaxy.modernized.customer;

/**
 * What an update-customer request may change: the nine columns of the CUSTOMER table (and of its VSAM copy). Text is
 * as entered, trailing blanks dropped; the stores' own widths are the adapters' concern.
 */
public record CustomerDetails(
        String firstName,
        String lastName,
        String dateOfBirth,
        String houseName,
        String houseNumber,
        String postcode,
        String mobilePhone,
        String homePhone,
        String emailAddress) {
}
