import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.LinkedHashMap;
import java.util.Map;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.compress.CompressionCodec;
import org.apache.hadoop.io.compress.GzipCodec;
import org.apache.hadoop.io.compress.Lz4Codec;
import org.apache.hadoop.io.compress.SnappyCodec;
import org.apache.hadoop.io.compress.ZStandardCodec;
import org.apache.hadoop.util.ReflectionUtils;

/**
 * Codec micro-benchmark: compresses and decompresses one file in memory, in one thread
 * (no disk, no network: the measured time is CPU time). Prints one CSV line per codec and repetition.
 *
 * Usage: spark-submit --master local[1] --class CodecBench compression-bench.jar <file> <reps>
 */
public class CodecBench {

    public static void main(String[] args) throws Exception {
        Path file = new Path(args[0]);
        int reps = Integer.parseInt(args[1]);
        byte[] data;
        try (InputStream in = file.getFileSystem(new Configuration()).open(file)) {
            data = in.readAllBytes();
        }

        // zstd-3 = Hadoop default level (HDFS files), zstd-1 = Spark default level (shuffle)
        Map<String, CompressionCodec> codecs = new LinkedHashMap<>();
        codecs.put("snappy", codec(SnappyCodec.class, 0));
        codecs.put("lz4", codec(Lz4Codec.class, 0));
        codecs.put("zstd-1", codec(ZStandardCodec.class, 1));
        codecs.put("zstd-3", codec(ZStandardCodec.class, 3));
        codecs.put("gzip", codec(GzipCodec.class, 0));

        System.out.println("codec,rep,input_bytes,compressed_bytes,compress_ms,decompress_ms");
        for (Map.Entry<String, CompressionCodec> c : codecs.entrySet()) {
            for (int rep = 0; rep <= reps; rep++) {     // rep 0 warms up the JVM, it is not printed
                long t0 = System.nanoTime();
                ByteArrayOutputStream compressed = new ByteArrayOutputStream();
                try (OutputStream out = c.getValue().createOutputStream(compressed)) {
                    out.write(data);
                }
                long t1 = System.nanoTime();
                try (InputStream in = c.getValue().createInputStream(new ByteArrayInputStream(compressed.toByteArray()))) {
                    byte[] block = new byte[64 * 1024];
                    while (in.read(block) > 0) {
                    }
                }
                long t2 = System.nanoTime();

                if (rep > 0) {
                    System.out.printf("%s,%d,%d,%d,%d,%d%n", c.getKey(), rep, data.length, compressed.size(),
                            (t1 - t0) / 1_000_000, (t2 - t1) / 1_000_000);
                }
            }
        }
    }

    static CompressionCodec codec(Class<? extends CompressionCodec> codecClass, int zstdLevel) {
        Configuration conf = new Configuration();
        if (zstdLevel > 0) {
            conf.setInt("io.compression.codec.zstd.level", zstdLevel);
        }
        return ReflectionUtils.newInstance(codecClass, conf);
    }
}
