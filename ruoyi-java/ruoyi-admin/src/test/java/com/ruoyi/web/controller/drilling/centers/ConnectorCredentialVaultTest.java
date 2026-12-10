package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;
import java.util.Base64;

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

  @Test
  void freshNonceChangesCiphertextAndModifiedTagCannotDecrypt() {
    String first = ConnectorCredentialVault.encrypt("artificial-acceptance-secret", KEY);
    String second = ConnectorCredentialVault.encrypt("artificial-acceptance-secret", KEY);
    assertNotEquals(first, second);
    assertEquals(ConnectorCredentialVault.resolve(first, KEY), ConnectorCredentialVault.resolve(second, KEY));
    byte[] packed = Base64.getUrlDecoder().decode(first.substring("enc:v1:".length()));
    packed[packed.length - 1] ^= 1;
    String tampered = "enc:v1:" + Base64.getUrlEncoder().withoutPadding().encodeToString(packed);
    assertThrows(IllegalArgumentException.class, () -> ConnectorCredentialVault.resolve(tampered, KEY));
  }
}
