# SANITIZATION

Caminhos absolutos locais foram trocados por marcadores (<repo>, <worktree:nome>, <home>, <user>). Manifestos que registram o sha256 de arquivos alterados NÃO foram recalculados: o sha antigo permanece nos manifestos e a tabela abaixo mapeia antigo -> novo.

## Mantidos sem alteração (exceções)


## Arquivos alterados (sha256 antigo -> novo)

| arquivo | sha256 antigo | sha256 novo |
|---|---|---|
| `contracts/metrics/e5a-v1/PROVENANCE.md` | `eae1109f96a2f2b89b821a80dc52e82f7ceeb160d092e81fa56be159590843e2` | `39555455cddc444263355369f26e13569e801358c165b5abbebe8496d0ad6766` |
| `contracts/metrics/e5a-v1/REPORT.md` | `a5f47c3497abf18410ade5cbad688c88ec2a4041ef88ccb9ebc1c02939f86e82` | `1844e1e442b14b095edae669d31eab08a398878649f258e08135db559a507f9a` |
| `contracts/metrics/e5a-v1/local-audit.json` | `122a14e771d77285a30a496928692cee7e1eb446bbe2e5d62f7ce1f274dd5a6f` | `8bc6d9db4cfdff8473824a144863fe0a2669790961717730d8a1f8c0b121df5b` |
| `contracts/metrics/e5a-v1/verification.json` | `691883cb6c963d232c386a6ef822be971973d550da96a9a584b32a348d91db56` | `d842d23e5cd2c6a2272723fcfbb91244765f0a993ba2a18738387b9238968026` |
| `docs/plans/metrics/e5b-1/README.md` | `a33ff81188d87ab64b1f2884fdfbb1766026ea01d9d2f62d24c8168d78f090eb` | `ccd77bc91b98a29d5eb301a221af031a32e1301d930a055432df38d7c2f1eec6` |
| `docs/plans/metrics/e5b-3/README.md` | `a4d9733f05d6995d67af1e18e75e6693da37e1837ad8abd7a721c028cb5a58fe` | `966455b23365634769b3717af3a40d9219eb4e6b6dca11e1512ebe8b3f1aeeed` |
| `docs/plans/metrics/e5b-3/historical-1.0.0/README.md` | `6894bb0613c97fd3eb924ecb5dab0eb2e0fe1478857e24ca5476e11394137b9d` | `1b9f93963b5fc4d10cd034a1604730293c778f357d2d81db8786aa821dc51ba0` |
| `docs/plans/metrics/e5b-3-review/REVIEW.md` | `04c5c59f8f8624444da1d98efc88485ceda3c7e6c6937cb24000a8353538da00` | `3ca1308f523c1b7d50698e047d9d6b18adf1d1686d7a98913f4119d81b752619` |
| `docs/plans/metrics/e5b-4/README.md` | `35122e77a344e8bc7ef3e5ff53d2a2cb596513a4ee8d09b6cca4ed868f5dcc4c` | `5bf36180e67651188a613d3fdfa81a5cf80e701648a38a160fc6e8fb6991687c` |
| `docs/plans/metrics/e5b-5/README.md` | `76738c37bfa87eb436a9ab8accf004588b9389838f37f33394a9c069787a3489` | `e30b0f7b68ad410de4c87250db23a27ffff4a43b572167fcd88a8be808119aa1` |
| `docs/plans/metrics/e5b-5/java-build.txt` | `b0294692eff2292a095fa0e0586370a80c865820f7b428663c35479d74944fc7` | `0ba9c4391b4cdcf5c74869b304c02960501c36115d3497a2c6517fd0051a6d35` |
| `docs/plans/metrics/e5b-6/README.md` | `9f30a97212d1fb9cc4fe71d571309c5c2a429b1feaccfe7187d6630d33a5ea30` | `a35a9a2467012ec22ae80aa59d6c3eaf07330001e1a7d0e1cb16b184f192c7ec` |
| `docs/plans/metrics/e5b-6/inventory-final.json` | `861e3df478e6b380613f883f3da33e48059d95a66590029e918c3a070ef8d6e0` | `4acefeb867fba7e63352a50f6746c62eae0dd0c6a7602719d2d7d292cd3483d5` |
| `docs/plans/metrics/e5b-6/inventory.json` | `e0feebc3ed3a85133638f991f0a9595e3c0e0b824c076b8ead3e01cdc04e6f5f` | `aa965a6ab63936a3556d93499c5c1d687a08af6305961cf61bcedf2fbff54dea` |
| `docs/plans/metrics/e5b-6/java-build.txt` | `e53c8849aafb74d328f56df86405cd0b4cc1514c8d40150c9cd02cf97b6ee7e0` | `fd7865295d26777b9ced3362a1e1e1b7b16184b78e6fa1dcbcc8c201298fb145` |
| `docs/plans/metrics/e5b-6-review/real-proof-summary.json` | `f98680ab4e871386b7e84e7d2c913688cd8f7bbe8876bb1df2be129b5b2e92b6` | `f69a1c996b1d3993e831de661f82f9ec437b1e6d6d71a9b68a0466668d7bb61e` |
| `docs/plans/metrics/e5c-2/README.md` | `5be2069e151def8d58330e85e11bf9ee238524e6691fb3b0cb22d28387c2c85d` | `33d8277358b3bef008fa5c10595ce25be218e9423acc272076d199ae5de18b1c` |
| `docs/plans/metrics/e5c-2-review/ACCEPTANCE.md` | `887afc095ff3cb95bf33bab9239ddbbd863ba5f8d2e592d99a432068e677df54` | `8182d3b9c072fc044edbfcb7727478eb4d44e6ce416efceaf310f812bab2ea2e` |
| `docs/plans/metrics/e5c-3/REPORT.md` | `467a627ede2dfbcbb0fd679355cc8472da5434bb8966fe263ce11cf0e471588e` | `dbad8c57358d7d9067544ce54390bd7fb9d3998ce1f15fe66b0fe32391a1ef36` |
| `docs/plans/metrics/e5c-3r/README.md` | `6ad9e61c7aa7ad284b7cdb5fb987b3ed95a53b2af968f4720137bc5506dec247` | `10bc834af35efada2e320d4e516ba74278a02adf32c97fdd994a1dba3612834f` |
| `docs/plans/metrics/e5c-3r/REPORT.md` | `d33eb065a93c3dbacd4b8449776413be4d3c0c79e1bc2271c473af173e62913e` | `64cf0948e0616be146813bccc07d98e7a02da7164e89dec4e1d6a3ddc9cf27f9` |
| `docs/plans/metrics/e5c-3r/attempts.json` | `5f382cc7228089bcdd26fd2bf449307e842530d9ec8f1ecec887c257e0361002` | `db645c65a79f42ed88d3b2a7271959a57fa22a5b76caf28f94ed569615c5247f` |
| `docs/plans/metrics/e5c-3r/backup-verification.json` | `c40664812a1bb3267c67cb6bb08dab521b80fae50095406e3e35cee66b482d2f` | `dcb93abf9b7c8fcdbf9a9a7258bdea8fc35c16b4c4753cc07153b1482a618b3f` |
| `docs/plans/metrics/e5c-3r/inventory/files.json` | `6621d3edd13d8b417ee5dbbffef524b20ef567dde4a8e29ddbfa134312a78888` | `b83277ccb3a8bc27abb7e64f83c19da9359333c1ea3e53d4c610c71db4f5aedd` |
| `docs/plans/metrics/e5c-3r/inventory/sources.json` | `caefa5ef20c1fffc0f733024aa50f333c41e6cd1269c61a7771266c27bde7ea9` | `c0a74cd78ed3d0c7b0c37a0be44485839f1eab029a0465894775e8f4b189d456` |
| `docs/plans/metrics/e5c-3r/lab-config.json` | `2a84785f8f0390d7d246e5d1dcca92ffeb5314c5bdecf50dcf40a8adffcb8817` | `523b9023492b9670b008cd92be30e3c9ff7ec6f5544a547e46067d962ca553a1` |
| `docs/plans/metrics/e5c-3r/recovery-summary.json` | `9757b00a6e74273996442a61fa04c7a28fc9512b1b8305fdd682ff8c3d81ac64` | `342e52f40d80e2913d8ca4755781fd7453412faad562e42e9be75e23880acd3d` |
| `docs/plans/metrics/e5c-3r/restore-drill.json` | `b6aacd72bb7ad107a8bc333d817edabb6d412137bc8980c24fca36da4c62e6ee` | `0ba01b37fe7fd0c0715a1d72d8c23c86923bff87c667352334ca569ef41cde78` |
| `docs/plans/metrics/e5c-3r/run-paths-02.json` | `8502012f42e360eee46abf048e583681f4c1f38bfd86f61be7a2c269fd6bd761` | `0c2a2328257cd8cc635f68a5857dea088fd0f36c4cd4a4602103412a2b2d1f02` |
| `docs/plans/metrics/e5c-3r/run-paths.json` | `3461302965f2a013218bf70dd6f565b3bf941c0385094cf4c57d78b49a5dbaa4` | `dd60f79b073f384118c94578331250fd5b310205efc6c89841744b3f7e48c9fc` |
| `docs/plans/metrics/e5c-3r/tests/e5c1-initial-runtime-error.txt` | `c3db2f905990aaae981666eaf986616d049ad47db06d6452d3f890fd1452b97e` | `ae559e91bed64cd6f3661ce33bfbe1669e1b5f04d90388ff288bcef0f6232739` |
| `docs/plans/metrics/e5c-3r/tests/frontend-133.txt` | `7c034ea6c8dcfcb1699c8cc3e9f19a5a5687e767556205101400b674b9b95f56` | `42c7f00e9026761481feaad810a96128885b7f3629716e0b9671c441f142ca36` |
| `docs/plans/metrics/e5c-3r-review/backup.json` | `41c9cbf60ee6f6599adb0e49738efcd13e058bf2c1b4a116047161be58ca9c14` | `a263d450a14e0013312c3cccac62499f0c62da44385cb8e247df851093f70e07` |
| `docs/plans/metrics/e5c-3r-review/browser.json` | `b2bb59258dcceed46f815dd82ff7f17fdbc304242ce5d777f40598a25d1c67f8` | `9f44d36215e14c407d3a62795b7288ec28538be2040000e77cc8d87821338551` |
| `docs/plans/metrics/e5c-3r-review/http.json` | `d45da75434c01d57000b497de6f10b396fb79c285f54836f60519f59782229da` | `25d644d07f2f146119b28c94ba691bf741b687b573bd3671a89769cf6cae6636` |
| `docs/plans/metrics/e5c-3r-review/restore.json` | `0bdb3a0d5126634a3c88848065a7816b954861fe3f5a1ec7cd78e83ddef75523` | `848b1aa77beabe94b90fdf4e3c58392396403ad4a277b6085ecb321efedcfe85` |
| `docs/plans/metrics/e5c-3r-review/verification.json` | `e05c634807c1eee852df552560dff35ae3361f2a3bc657df78bec5e9b359b2c0` | `c1fea60ae1fd773fa70ad073347478dd4e7978bb1c485cf5bf60822dd513e8cf` |
| `docs/plans/metrics/identities-e5b34/README.md` | `ade09bdeb4c5c2241f0b8ad6176bbf1ad8f1f283ce0ded63d7537363fdd494cb` | `6d3d2f18de5173956023167a922421d5ec04f94a8842bff721d481edb95845bb` |
| `docs/plans/metrics/identities-e5b34/database-verification.json` | `1e902c9266fc913499569cc3c955bcf768a4e25e6aba41db2bd1724e9dc390e2` | `8ea323485877380ce56327b7efb130f89ff1eb33a207af279a2a2627ac95a0dc` |
| `docs/plans/metrics/identities-e5b34/examples/materialized/input.json` | `ec571bfdb233dfcb6ad980609a722dafed64fde081bb5a95c1504866276e74b1` | `bd44eb09d9a917f3f59ad0e21ee80b660f4451b6346a72a30fc90042a652d3b5` |
| `docs/plans/metrics/identities-e5b34/examples/materialized/lineage.json` | `a20fde79d84a19b91f5cd68fc63cc73052ec9be095762ac5ef6e333ee779734e` | `6397072dcf38357fc4d71007909dff7685bdce00a3a08bbde48af652fc44d564` |
| `docs/plans/metrics/identities-e5b34-review/database-proof.json` | `590a50dd32ff6a9941c10a462f6e48082c2d3bc7d082022e4ddfe1ebfbd0b28e` | `b535a631b2e3ce18f92e05970b9231ff4044b226e37c4700a18582c710a0301d` |
