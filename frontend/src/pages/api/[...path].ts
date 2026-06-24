import type { NextApiRequest, NextApiResponse } from 'next';

const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000';

export const config = {
  api: {
    responseLimit: '10mb',
    bodyParser: true,
  },
};

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  const { path } = req.query;
  const segments = Array.isArray(path) ? path : [path];

  // Build backend path — prefix with "api/" for v2/circuit/components/projects
  let backendPath = segments.join('/');
  if (segments[0] === 'v2' || segments[0] === 'circuit' || segments[0] === 'components' || segments[0] === 'projects') {
    backendPath = 'api/' + backendPath;
  }

  const url = `${BACKEND_URL}/${backendPath}`;
  console.log(`[PROXY] ${req.method} ${url}`);

  try {
    const headers: Record<string, string> = {};
    if (req.headers['content-type']) {
      headers['Content-Type'] = req.headers['content-type'];
    }

    const fetchOptions: RequestInit = {
      method: req.method,
      headers,
    };

    if (req.method !== 'GET' && req.body) {
      fetchOptions.body = typeof req.body === 'string' ? req.body : JSON.stringify(req.body);
    }

    const response = await fetch(url, fetchOptions);
    const data = await response.text();
    console.log(`[PROXY] Response: ${response.status} (${data.length} bytes)`);

    res.status(response.status).setHeader('Content-Type', 'application/json').send(data);
  } catch (error: any) {
    console.error(`[PROXY] Error: ${error.message}`);
    res.status(502).json({ error: `Backend unreachable: ${error.message}` });
  }
}
