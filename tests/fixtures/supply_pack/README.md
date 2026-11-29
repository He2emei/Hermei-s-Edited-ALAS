# CN weekly supply-pack evidence

Selected and unselected navigation samples are actual 2026-10-28 account2
frames. They distinguish the current 优惠礼包 row from 茗的精选. The 400-diamond
preview is an actual account1 read-only view that was cancelled, with no purchase.

`current-selected-recommend-shop.png` is an anonymized 1280x720 template canvas
cropped from the 2026-11-29 current weekly-pack screen. Only the selected 茗的精选
sidebar row is retained; all other pixels are black. It is used to prove that the
generic 优惠礼包 matcher does not recognize the selected weekly-pack list and that
the CN-specific route does.

`weekly-overflow-warning-17.png` and `weekly-overflow-warning-18.png` are two
dialog-only crops from the 2026-11-29 resource-cap warning. Each retains only the
dialog title, exact warning text, and cancel/confirm controls on a black canvas;
no store contents, balances, character art, or account frame are included.

The zero-preview and zero-confirmation samples use the shared purchase dialog
from the 2026-10-24 event reward. They test amount/name/control recognition and
are not evidence of a successful weekly-pack purchase. The weekly pack had
already been claimed manually on both accounts when this fix was investigated.

The real confirmation source is `alas2-free-III-zero-price-preview-buy.png` in
`code_workflow/evidence/2026-10-24-evening-care`. A similarly named
`free-III-confirm-0.png` actually shows GET_ITEMS. Native screenshots and tests
use RGB. Button runtime images must retain the native 1280x720 coordinate canvas.
