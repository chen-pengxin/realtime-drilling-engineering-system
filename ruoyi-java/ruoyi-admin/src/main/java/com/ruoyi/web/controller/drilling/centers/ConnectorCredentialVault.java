package com.ruoyi.web.controller.drilling.centers;

import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;
import java.util.HexFormat;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** Encrypts connector credentials before they are written to the database. */
final class ConnectorCredentialVault {
  private static final String PREFIX = "enc:v1:";
  private static final byte[] AAD = PREFIX.getBytes(StandardCharsets.US_ASCII);
  private static final SecureRandom RANDOM = new SecureRandom();

  private ConnectorCredentialVault() {}

  static String encrypt(String plaintext, String keyHex) {
    if (plaintext == null || plaintext.isBlank()) throw new IllegalArgumentException("接口凭据不能为空");
    try {
      byte[] nonce = new byte[12];
      RANDOM.nextBytes(nonce);
      Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
      cipher.init(Cipher.ENCRYPT_MODE, key(keyHex), new GCMParameterSpec(128, nonce));
      cipher.updateAAD(AAD);
      byte[] encrypted = cipher.doFinal(plaintext.getBytes(StandardCharsets.UTF_8));
      byte[] packed = Arrays.copyOf(nonce, nonce.length + encrypted.length);
      System.arraycopy(encrypted, 0, packed, nonce.length, encrypted.length);
      return PREFIX + Base64.getUrlEncoder().withoutPadding().encodeToString(packed);
    } catch (IllegalArgumentException ex) {
      throw ex;
    } catch (Exception ex) {
      throw new IllegalStateException("接口凭据加密失败", ex);
    }
  }

  static String resolve(String stored, String keyHex) {
    if (stored == null || stored.isBlank()) return "";
    if (stored.startsWith(PREFIX)) {
      try {
        byte[] packed = Base64.getUrlDecoder().decode(stored.substring(PREFIX.length()));
        if (packed.length < 29) throw new IllegalArgumentException("stored credential is truncated");
        byte[] nonce = Arrays.copyOfRange(packed, 0, 12);
        byte[] ciphertext = Arrays.copyOfRange(packed, 12, packed.length);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key(keyHex), new GCMParameterSpec(128, nonce));
        cipher.updateAAD(AAD);
        return new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);
      } catch (Exception ex) {
        throw new IllegalArgumentException("接口凭据无法解密，请检查服务端加密密钥", ex);
      }
    }
    if (stored.matches("env:[A-Z][A-Z0-9_]{2,100}")) {
      String value = System.getenv(stored.substring(4));
      if (value == null || value.isBlank()) throw new IllegalArgumentException("服务端凭据环境变量未配置");
      return value;
    }
    throw new IllegalArgumentException("接口凭据存储格式无效");
  }

  private static SecretKeySpec key(String keyHex) {
    if (keyHex == null || !keyHex.matches("(?i)[0-9a-f]{64}"))
      throw new IllegalArgumentException("服务端必须配置64位十六进制 DRILLING_CONNECTOR_CREDENTIAL_KEY");
    return new SecretKeySpec(HexFormat.of().parseHex(keyHex), "AES");
  }
}
