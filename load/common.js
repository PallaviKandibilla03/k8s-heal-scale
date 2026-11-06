// Online Boutique request mix, following the task weights of the application's bundled load
// generator: index 1, setCurrency 2, browseProduct 10, addToCart 2, viewCart 3, checkout 1.
// Every choice is a fixed rotation by iteration number, so every run sends the same sequence.
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';

export const BASE_URL = __ENV.BASE_URL || 'http://frontend.boutique.svc.cluster.local';
export const RATE = Number(__ENV.RATE || 10); // base rate R, iterations per second

// Scheduled rate as iterations per minute for a multiple of R (whole numbers for k6)
export const perMinute = (factor) => Math.round(RATE * 60 * factor);

// Connection model: by default each k6 virtual user keeps its keep-alive connections across
// iterations. With NEW_CONNECTION_PER_ITERATION=true each iteration opens new connections, as a
// new shopper would (cookies are already reset per iteration).
export const connectionOptions = {
  noVUConnectionReuse: __ENV.NEW_CONNECTION_PER_ITERATION === 'true',
};

const PRODUCTS = ['0PUK6V6EV0', '1YMWWN1N4O', '2ZYFJ3GM2N', '66VCHSJNUP', '6E92ZMYYFZ',
  '9SIQT8TOJO', 'L9ECAV7KIM', 'LS4PSXUNUM', 'OLJCESPC7Z'];
const CURRENCIES = ['EUR', 'USD', 'JPY', 'CAD', 'GBP', 'TRY'];

// 19-slot cycle with the upstream weights, interleaved so actions are evenly spread
const CYCLE = ['browse', 'index', 'browse', 'viewCart', 'browse', 'setCurrency', 'browse',
  'addToCart', 'browse', 'viewCart', 'browse', 'checkout', 'browse', 'setCurrency', 'browse',
  'addToCart', 'browse', 'viewCart', 'browse'];

// Fixed checkout details; the card number is a test Visa number that passes the Luhn check
const CHECKOUT_FORM = {
  email: 'customer@example.com',
  street_address: '1600 Amphitheatre Parkway',
  zip_code: '94043',
  city: 'Mountain View',
  state: 'CA',
  country: 'United States',
  credit_card_number: '4432801561520454',
  credit_card_expiration_month: '1',
  credit_card_expiration_year: '2035',
  credit_card_cvv: '672',
};

function get(path, name) {
  const res = http.get(`${BASE_URL}${path}`, { tags: { name } });
  check(res, { 'status 200': (r) => r.status === 200 });
}

function post(path, body, name) {
  const res = http.post(`${BASE_URL}${path}`, body, { tags: { name } });
  check(res, { 'status 200': (r) => r.status === 200 });
}

function addToCart(i) {
  const product = PRODUCTS[i % PRODUCTS.length];
  get(`/product/${product}`, 'product');
  post('/cart', { product_id: product, quantity: String((i % 10) + 1) }, 'cart_add');
}

export function action() {
  const i = exec.scenario.iterationInTest;
  switch (CYCLE[i % CYCLE.length]) {
    case 'index':
      get('/', 'index');
      break;
    case 'setCurrency':
      post('/setCurrency', { currency_code: CURRENCIES[i % CURRENCIES.length] }, 'set_currency');
      break;
    case 'browse':
      get(`/product/${PRODUCTS[i % PRODUCTS.length]}`, 'product');
      break;
    case 'viewCart':
      get('/cart', 'cart_view');
      break;
    case 'addToCart':
      addToCart(i);
      break;
    case 'checkout':
      addToCart(i);
      post('/cart/checkout', CHECKOUT_FORM, 'checkout');
      break;
  }
}
