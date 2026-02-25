/**
 * Type definitions for AWS DCV (Desktop Cloud Visualization) Web Client SDK
 *
 * The DCV SDK is loaded globally via script tag in index.html
 * and provides real-time browser streaming capabilities.
 */

declare global {
  interface Window {
    dcv: DCVNamespace;
  }
}

interface DCVNamespace {
  /**
   * Log levels for DCV SDK
   */
  LogLevel: {
    ERROR: number;
    WARN: number;
    INFO: number;
    DEBUG: number;
    TRACE: number;
  };

  /**
   * Set the log level for DCV SDK
   */
  setLogLevel: (level: number) => void;

  /**
   * Authenticate with DCV server using presigned URL
   */
  authenticate: (
    url: string,
    options: {
      promptCredentials?: () => void;
      error?: (auth: any, error: any) => void;
      success?: (auth: any, result: any[]) => void;
      httpExtraSearchParams?: () => URLSearchParams;
    }
  ) => void;

  /**
   * Connect to DCV stream
   */
  connect: (options: {
    url: string;
    sessionId: string;
    authToken: string;
    divId: string;
    observers?: {
      httpExtraSearchParams?: () => URLSearchParams;
    };
  }) => Promise<DCVConnection>;
}

interface DCVConnection {
  /**
   * Disconnect from DCV stream
   */
  disconnect: () => void;
}

export {};
