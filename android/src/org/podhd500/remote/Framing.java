package org.podhd500.remote;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.zip.Inflater;

/** Message framing of the bridge link (docs/link-protocol.md); mirror of bridge/ble/link.py. */
final class Framing {
    static final int START = 0x80;
    static final int FLAG_DEFLATE = 0x01;

    private Framing() {}

    /** JSON text -> message bytes: [flags][length u24 LE][payload]. The phone never compresses. */
    static byte[] pack(String json) {
        byte[] payload = json.getBytes(StandardCharsets.UTF_8);
        byte[] message = new byte[4 + payload.length];
        message[0] = 0;
        message[1] = (byte) payload.length;
        message[2] = (byte) (payload.length >> 8);
        message[3] = (byte) (payload.length >> 16);
        System.arraycopy(payload, 0, message, 4, payload.length);
        return message;
    }

    /** Cuts messages into chunks: byte 0 = (first chunk ? 0x80 : 0) | running counter (7 bits). */
    static final class Chunker {
        private int counter;

        List<byte[]> split(byte[] message, int size) {
            List<byte[]> out = new ArrayList<>();
            int step = Math.max(size, 6) - 1;
            for (int i = 0; i < message.length; i += step) {
                int n = Math.min(step, message.length - i);
                byte[] chunk = new byte[n + 1];
                chunk[0] = (byte) ((i == 0 ? START : 0) | counter);
                System.arraycopy(message, i, chunk, 1, n);
                counter = (counter + 1) & 0x7F;
                out.add(chunk);
            }
            return out;
        }
    }

    /** Rebuilds messages from chunks. A counter jump means lost chunks: the partial message is dropped and gaps goes up. */
    static final class Reassembler {
        private int expect = -1, need, flags;
        private ByteArrayOutputStream buf;
        int gaps;

        /** @return the JSON text of a completed message, or null */
        String feed(byte[] chunk) {
            if (chunk == null || chunk.length == 0) return null;
            int head = chunk[0] & 0xFF, count = head & 0x7F;
            if (expect >= 0 && count != expect) {
                gaps++;
                buf = null;
            }
            expect = (count + 1) & 0x7F;
            if ((head & START) != 0) {
                if (chunk.length < 5) {
                    buf = null;
                    return null;
                }
                flags = chunk[1] & 0xFF;
                need = (chunk[2] & 0xFF) | ((chunk[3] & 0xFF) << 8) | ((chunk[4] & 0xFF) << 16);
                buf = new ByteArrayOutputStream(need);
                buf.write(chunk, 5, chunk.length - 5);
            } else if (buf == null) {
                return null;
            } else {
                buf.write(chunk, 1, chunk.length - 1);
            }
            if (buf.size() < need) return null;
            byte[] data = buf.toByteArray();
            buf = null;
            try {
                if ((flags & FLAG_DEFLATE) != 0) data = inflate(data, need);
                else if (data.length > need) data = java.util.Arrays.copyOf(data, need);
                return new String(data, StandardCharsets.UTF_8);
            } catch (Exception e) {
                gaps++;
                return null;
            }
        }

        private static byte[] inflate(byte[] data, int length) throws Exception {
            Inflater inflater = new Inflater();
            inflater.setInput(data, 0, length);
            ByteArrayOutputStream out = new ByteArrayOutputStream(length * 4);
            byte[] block = new byte[4096];
            while (!inflater.finished()) {
                int n = inflater.inflate(block);
                if (n == 0 && (inflater.needsInput() || inflater.needsDictionary())) throw new Exception("truncated");
                out.write(block, 0, n);
            }
            inflater.end();
            return out.toByteArray();
        }
    }
}
