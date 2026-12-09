package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class ConnectorCredentialVaultTest {
  private static final String KEY = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff";

  @Test
  void encryptsAndAuthenticatesCredentialAtRest() {
    String plaintext = "Driver=ODBC;Server=local;PWD=sample-secret";
    String encrypted = ConnectorCredentialVault.encrypt(plaintext, KEY);

    assertNotEquals(plaintext, encrypted);
    assertEquals(plaintext, ConnectorCredentialVault.resolve(encrypted, KEY));
    assertThrows(IllegalArgumentException.class,
        () -> ConnectorCredentialVault.resolve(encrypted,
            "ffeeddccbbaa99887766554433221100ffeeddccbbaa99887766554433221100"));
  }

  @Test
  void rejectsPlainCredentialsWhenEncryptionKeyIsMissing() {
    assertThrows(IllegalArgumentException.class,
        () -> ConnectorCredentialVault.encrypt("secret", ""));
  }
}
