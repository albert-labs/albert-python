# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.83.0](https://github.com/albert-labs/albert-python/compare/v1.82.0...v1.83.0) (2026-12-28)


### Features

* **design_spaces:** add get_inventory for a space's effective inventory ([#1050](https://github.com/albert-labs/albert-python/issues/1050)) ([37e9eec](https://github.com/albert-labs/albert-python/commit/37e9eec149c928dcde927cf8eb185c3a58188b8c))
* **design-spaces:** add optional version to apply for conflict-safe edits ([#1051](https://github.com/albert-labs/albert-python/issues/1051)) ([ee885ef](https://github.com/albert-labs/albert-python/commit/ee885ef249bfe9770cc20b6b0f14f009e723b14f))


### Bug Fixes

* **custom-templates:** accept saved template variations ([#1045](https://github.com/albert-labs/albert-python/issues/1045)) ([e21d594](https://github.com/albert-labs/albert-python/commit/e21d594701a737593ce711deef4ae3028baebf4d))
* **custom-templates:** accept task category aliases ([#1061](https://github.com/albert-labs/albert-python/issues/1061)) ([f534cba](https://github.com/albert-labs/albert-python/commit/f534cba2c935a56092d4820822900da91aee0c74))
* **inventory:** preserve omitted metadata keys on update ([#1059](https://github.com/albert-labs/albert-python/issues/1059)) ([5ead766](https://github.com/albert-labs/albert-python/commit/5ead766d7da155ab0c3498c0d75c8a75c9ab2811))
* **inventory:** save CAS classification on create and warn when missing ([#1022](https://github.com/albert-labs/albert-python/issues/1022)) ([4b6d6f4](https://github.com/albert-labs/albert-python/commit/4b6d6f4d2f7025f2db8b22a5a1bc801f07670db0))
* **product-design:** accept a single functionValue string in unpacked products ([#1042](https://github.com/albert-labs/albert-python/issues/1042)) ([8d1165b](https://github.com/albert-labs/albert-python/commit/8d1165badf3b7b434032242cc504b56be4aa9e33))
* **sheets:** support Process Design row moves ([#1060](https://github.com/albert-labs/albert-python/issues/1060)) ([dd4d094](https://github.com/albert-labs/albert-python/commit/dd4d094af6369c2902d2a3657962c36b6b63a2f3))
* **tasks:** send batch size changes for kept inventory items on task update (AI-3368) ([#1043](https://github.com/albert-labs/albert-python/issues/1043)) ([fd8b8b9](https://github.com/albert-labs/albert-python/commit/fd8b8b9d5883d42bd10ae70834c3e2ae4e44d18b))


### Documentation

* **agents:** align docstring example with wording rules ([#1062](https://github.com/albert-labs/albert-python/issues/1062)) ([8a0e14e](https://github.com/albert-labs/albert-python/commit/8a0e14e53993f4f694203ef9f7d7b01eb01743a2))
* **data-templates:** document calculation expression rules ([#1058](https://github.com/albert-labs/albert-python/issues/1058)) ([07b9baa](https://github.com/albert-labs/albert-python/commit/07b9baa91d5afb8bb4fc87939dd40266cc6f799b))
* **property-data:** document bulk write value limit ([#1057](https://github.com/albert-labs/albert-python/issues/1057)) ([eeef35b](https://github.com/albert-labs/albert-python/commit/eeef35b481e1da0856a71c55c1488eadb53521c1))

## [1.82.0](https://github.com/albert-labs/albert-python/compare/v1.81.2...v1.82.0) (2026-12-18)


### Features

* **reports:** run "reports" category templates and keep qualified IDs (AI-3241) ([#1049](https://github.com/albert-labs/albert-python/issues/1049)) ([0a4af68](https://github.com/albert-labs/albert-python/commit/0a4af68cf98a7435ff70abb792f9f1349de38964))
* **session:** add async put method ([#1033](https://github.com/albert-labs/albert-python/issues/1033)) ([4189364](https://github.com/albert-labs/albert-python/commit/41893648f8a57d877a2e24117f9ab945b89805e4))
* **smart-datasets:** add experiment comparison methods (ML-2344) ([#1036](https://github.com/albert-labs/albert-python/issues/1036)) ([bbf6b14](https://github.com/albert-labs/albert-python/commit/bbf6b14a3709847069060ac4ee8ac600ffbcbb70))


### Documentation

* improve dark-mode link contrast ([#1048](https://github.com/albert-labs/albert-python/issues/1048)) ([1599582](https://github.com/albert-labs/albert-python/commit/15995822cc84f2ce7300a875b3ad826ce931f9a8))
* **notebooks:** document supported search sort fields ([#1040](https://github.com/albert-labs/albert-python/issues/1040)) ([515f106](https://github.com/albert-labs/albert-python/commit/515f10687c28fe7c4fc513883f3f4641088745dc))
* **sds:** remove beta labels ([#1041](https://github.com/albert-labs/albert-python/issues/1041)) ([96d3b9d](https://github.com/albert-labs/albert-python/commit/96d3b9d3aa035e0ddb4916935f873cd69e9ae1b7))
* **tasks:** add custom task template examples ([#1047](https://github.com/albert-labs/albert-python/issues/1047)) ([569cce2](https://github.com/albert-labs/albert-python/commit/569cce26040cc156b52381ca00977023c1b25c5c))

## [1.81.2](https://github.com/albert-labs/albert-python/compare/v1.81.1...v1.81.2) (2026-12-11)


### Documentation

* **substance-v4:** remove beta labels ([#1038](https://github.com/albert-labs/albert-python/issues/1038)) ([a0a529c](https://github.com/albert-labs/albert-python/commit/a0a529c070d4235463e06a995b52712e0e1376cb))

## [1.81.1](https://github.com/albert-labs/albert-python/compare/v1.81.0...v1.81.1) (2026-12-11)


### Bug Fixes

* **chat:** remove chat collections from the SDK ([#1031](https://github.com/albert-labs/albert-python/issues/1031)) ([b991bbb](https://github.com/albert-labs/albert-python/commit/b991bbb82a91f567dda4a03bc4be9397791dcb28))
* **data-templates:** preserve unset column fields ([#1018](https://github.com/albert-labs/albert-python/issues/1018)) ([e5bcef1](https://github.com/albert-labs/albert-python/commit/e5bcef1b929009604795fab96c97ec1020075101))
* **search:** keep results readable when source_field is set ([#969](https://github.com/albert-labs/albert-python/issues/969)) ([94ed6ff](https://github.com/albert-labs/albert-python/commit/94ed6ff42553a331ff2dc95ca13c4fc32e2fc697))


### Documentation

* **migration:** require SDK 1.81.0 for increased intervals ([#1037](https://github.com/albert-labs/albert-python/issues/1037)) ([3bd4119](https://github.com/albert-labs/albert-python/commit/3bd4119e9f2bca7fcfa381d53729eee1880ffdec))

## [1.81.0](https://github.com/albert-labs/albert-python/compare/v1.80.0...v1.81.0) (2026-12-09)


### Features

* add proxy configuration to the SDK ([#975](https://github.com/albert-labs/albert-python/issues/975)) ([575f233](https://github.com/albert-labs/albert-python/commit/575f2331166d8dcc751b97010ba746c3050bf0e4))
* **entity-types:** support typed custom field defaults ([#1028](https://github.com/albert-labs/albert-python/issues/1028)) ([c78aaa5](https://github.com/albert-labs/albert-python/commit/c78aaa57fb2887f33e5bf5746eaa2ddbd214b8ca))
* **smart-datasets:** target summary, associations and contrast methods (ML-2305) ([#1029](https://github.com/albert-labs/albert-python/issues/1029)) ([03b254f](https://github.com/albert-labs/albert-python/commit/03b254f1b6681277ddc4e2cd2e6cdd64b4d1b795))


### Bug Fixes

* **data-templates:** allow new columns during update ([#1020](https://github.com/albert-labs/albert-python/issues/1020)) ([cbb4581](https://github.com/albert-labs/albert-python/commit/cbb45813e1df0732018a39d2f2c5b65b56bf6dc9))
* **lots:** allow supported status updates ([#968](https://github.com/albert-labs/albert-python/issues/968)) ([2f0d441](https://github.com/albert-labs/albert-python/commit/2f0d4416c9edeb8f0faad30c85e21b6c29bfdd34))
* **parameters:** stop sending special_type, rejected by parameter group and target APIs (AI-3305) ([#1030](https://github.com/albert-labs/albert-python/issues/1030)) ([0b98111](https://github.com/albert-labs/albert-python/commit/0b981118b080485c2da23ef3c508908e0845b203))
* **substances:** accept inciname as a v4 identifier type ([#1016](https://github.com/albert-labs/albert-python/issues/1016)) ([1bddd04](https://github.com/albert-labs/albert-python/commit/1bddd049803e38a28a5f773282ac5da280978ed6))
* **tasks:** preserve enum option IDs in combinations ([#1024](https://github.com/albert-labs/albert-python/issues/1024)) ([65342f4](https://github.com/albert-labs/albert-python/commit/65342f44c396e7d853ffa8bc56d70f86ae3459a9))
* **updates:** preserve unset fields across resources ([#1021](https://github.com/albert-labs/albert-python/issues/1021)) ([b7953a1](https://github.com/albert-labs/albert-python/commit/b7953a13a0ce84979610892738d485bca0f3e6ec))

## [1.80.0](https://github.com/albert-labs/albert-python/compare/v1.79.0...v1.80.0) (2026-12-04)


### Features

* **design_model_configs:** beta extra features, labels, estimator, and key-based get_references (AIM-1367, ML-2291) ([#1014](https://github.com/albert-labs/albert-python/issues/1014)) ([59247f6](https://github.com/albert-labs/albert-python/commit/59247f639bd1f722b0d1b5fe2d7ba395e2d97f1f))
* **units_v4:** add Units V4 coverage ([#753](https://github.com/albert-labs/albert-python/issues/753)) ([6b09057](https://github.com/albert-labs/albert-python/commit/6b090571862df799b57b259732fc63191ecaa971))


### Bug Fixes

* **sheets:** restrict formulation clear to product design cells ([#1007](https://github.com/albert-labs/albert-python/issues/1007)) ([803cecf](https://github.com/albert-labs/albert-python/commit/803cecf67c0cc114bb200e0e5c6442e09d1979fa))
* **sheets:** support Process Design row deletion ([#1019](https://github.com/albert-labs/albert-python/issues/1019)) ([4f34abb](https://github.com/albert-labs/albert-python/commit/4f34abb893389008913564bb43c0abe638910582))

## [1.79.0](https://github.com/albert-labs/albert-python/compare/v1.78.0...v1.79.0) (2026-12-02)


### Features

* **design_spaces:** beta labels, constraints, descriptions and names (AIM-1358, ML-2213) ([#989](https://github.com/albert-labs/albert-python/issues/989)) ([90d9a0b](https://github.com/albert-labs/albert-python/commit/90d9a0bcde1da074686b1e7bc2c8717dc596f7be))
* **python:** deprecate Python 3.10 with support through 2027-02-28 ([#999](https://github.com/albert-labs/albert-python/issues/999)) ([6138602](https://github.com/albert-labs/albert-python/commit/613860237b3462cda848aeb657d6ab66a61b2631))


### Bug Fixes

* **attachments:** preserve unset metadata fields on update ([#1002](https://github.com/albert-labs/albert-python/issues/1002)) ([7709826](https://github.com/albert-labs/albert-python/commit/770982606163cada61d0c2735353509ad0f83d07))
* **custom-templates:** serialize notebook IDs as id ([#1010](https://github.com/albert-labs/albert-python/issues/1010)) ([cb6d137](https://github.com/albert-labs/albert-python/commit/cb6d1375bcd15369435b0822586c5d16f0b5ec91))
* **entity_types:** preserve unset searchQueryString fields on update ([#1006](https://github.com/albert-labs/albert-python/issues/1006)) ([9046211](https://github.com/albert-labs/albert-python/commit/9046211ba92cd21cbbb7394dc3c15c985a16b961))
* **projects:** correct reference formula type updates ([#1011](https://github.com/albert-labs/albert-python/issues/1011)) ([6f331ce](https://github.com/albert-labs/albert-python/commit/6f331ce783b416a06cce9656cb222e65f9090d7b))
* **release:** correct pull request links in release notes ([#996](https://github.com/albert-labs/albert-python/issues/996)) ([3a5c968](https://github.com/albert-labs/albert-python/commit/3a5c9684866ab97ff198b363ec5e89881fff1dc9))
* **substances:** batch v4 metadata patches, expose CAS substance_id ([#1015](https://github.com/albert-labs/albert-python/issues/1015)) ([46e4d3a](https://github.com/albert-labs/albert-python/commit/46e4d3af9fd831d509aee589150a55eba1e865b9))
* **targets:** persist managed labelId on Target ([#997](https://github.com/albert-labs/albert-python/issues/997)) ([566cdc2](https://github.com/albert-labs/albert-python/commit/566cdc25690379b64ca01149c044713678a9d485))
* **units:** support unit families in v3 values ([#1004](https://github.com/albert-labs/albert-python/issues/1004)) ([dad3d1c](https://github.com/albert-labs/albert-python/commit/dad3d1c17972b5485a0accf86bb79b6f85b30c0b))


### Documentation

* keep public comments platform-neutral and clarify commit types ([#1009](https://github.com/albert-labs/albert-python/issues/1009)) ([daa16de](https://github.com/albert-labs/albert-python/commit/daa16de7b170279939e6002ba26f0ce76296371f))

## [1.78.0](https://github.com/albert-labs/albert-python/compare/v1.77.0...v1.78.0) (2026-11-23)


### Features

* **data-templates:** use cursor pagination for search ([#971](https://github.com/albert-labs/albert-python/issues/971)) ([052df4b](https://github.com/albert-labs/albert-python/commit/052df4b7cfd10de2a5bbbc65679387aefc79d2ee))


### Documentation

* **migration:** restructure the increased intervals guide ([#995](https://github.com/albert-labs/albert-python/issues/995)) ([2d19545](https://github.com/albert-labs/albert-python/commit/2d195451b8eba06d5a8015b05732dce6f077cab1))

## [1.77.0](https://github.com/albert-labs/albert-python/compare/v1.76.1...v1.77.0) (2026-11-23)


### Features

* **data-columns:** add scroll search pagination ([#972](https://github.com/albert-labs/albert-python/issues/972)) ([cbc14d6](https://github.com/albert-labs/albert-python/commit/cbc14d66b52009ad0fa6402719a44f1b157e681e))
* **lots:** add reactivate for deleted lots ([#984](https://github.com/albert-labs/albert-python/issues/984)) ([7d5ae27](https://github.com/albert-labs/albert-python/commit/7d5ae27467562d62f267a25c18ba54adff11ed44))
* **parameter-groups:** add cursor search pagination ([#979](https://github.com/albert-labs/albert-python/issues/979)) ([ffe33ef](https://github.com/albert-labs/albert-python/commit/ffe33ef3ae4e1621af469c7af18f3c5d16b44a25))
* **parameters:** add cursor-paginated search ([#973](https://github.com/albert-labs/albert-python/issues/973)) ([edce8c3](https://github.com/albert-labs/albert-python/commit/edce8c3018d1ac578e1f227fcc2f85cb3220e792))
* **property-data:** fill interval setpoints and add interval_row_key on increased-intervals tenants ([#956](https://github.com/albert-labs/albert-python/issues/956)) ([4307f4b](https://github.com/albert-labs/albert-python/commit/4307f4b2c9dad5b89d1ec370fce29f63e1e6c42c))
* **storage_locations:** filter get_by_name by location ([#982](https://github.com/albert-labs/albert-python/issues/982)) ([baa1a3c](https://github.com/albert-labs/albert-python/commit/baa1a3cbe99a3f902f746c98a72797d44d3e8603))
* **tasks:** generate block combinations automatically on increased-intervals tenants ([#959](https://github.com/albert-labs/albert-python/issues/959)) ([efa613b](https://github.com/albert-labs/albert-python/commit/efa613bfb163a366d1a0aad621efe7d8ac71985f))


### Bug Fixes

* **intervals:** accept any interval ID form and rewrite the migration guide ([#962](https://github.com/albert-labs/albert-python/issues/962)) ([f84efcc](https://github.com/albert-labs/albert-python/commit/f84efcc0820b58cba2d55bf38b090f4cab9b73d8))
* **lambda:** use image Python for layer catalog ([#990](https://github.com/albert-labs/albert-python/issues/990)) ([8c5fad2](https://github.com/albert-labs/albert-python/commit/8c5fad25dce4958dab2259cef7bcb73691516e2b))
* **property-data:** update existing trials given by ROW chain or barcode ([#993](https://github.com/albert-labs/albert-python/issues/993)) ([eb306d7](https://github.com/albert-labs/albert-python/commit/eb306d7aeb042c1e10ef11dc59892196aec76522))


### Documentation

* **intervals:** remove increased intervals beta warnings ([#992](https://github.com/albert-labs/albert-python/issues/992)) ([ef2bf64](https://github.com/albert-labs/albert-python/commit/ef2bf64dc8ba75fa72b277b7cf3a508d255981f7))
* **migration:** update increased intervals guide for 1.77.0 ([#991](https://github.com/albert-labs/albert-python/issues/991)) ([dfa8c50](https://github.com/albert-labs/albert-python/commit/dfa8c508b5967f032deb8d13e3b146d33f6767ac))
* **sheets:** document LST ids for list-backed cell writes ([#980](https://github.com/albert-labs/albert-python/issues/980)) ([6d5eadd](https://github.com/albert-labs/albert-python/commit/6d5eadd9f911ee09d718bc0f550a61229ce6d86e))

## [1.76.1](https://github.com/albert-labs/albert-python/compare/v1.76.0...v1.76.1) (2026-11-19)


### Bug Fixes

* **entity-types:** allow omitted customFields.hidden ([#983](https://github.com/albert-labs/albert-python/issues/983)) ([493d0d8](https://github.com/albert-labs/albert-python/commit/493d0d8042ba535c6d4d5aa52a1094327e1fcd45))

## [1.76.0](https://github.com/albert-labs/albert-python/compare/v1.75.0...v1.76.0) (2026-11-18)


### Features

* **descriptors:** add client.descriptors collection ([#963](https://github.com/albert-labs/albert-python/issues/963)) ([5881ffd](https://github.com/albert-labs/albert-python/commit/5881ffda2356f00c3fa720cca92a093edb90bfee))
* **notebooks:** add single-block and version-history methods ([#954](https://github.com/albert-labs/albert-python/issues/954)) ([ca47dec](https://github.com/albert-labs/albert-python/commit/ca47dec41ac22c1083a4135a49df052fe6b46c7c))
* **sheets:** add inventory rows to an existing section ([#932](https://github.com/albert-labs/albert-python/issues/932)) ([9561f0e](https://github.com/albert-labs/albert-python/commit/9561f0e0d1f82119e98acb18102b3fbb2448124b))


### Bug Fixes

* **lambda:** restore layer catalog publishing ([#976](https://github.com/albert-labs/albert-python/issues/976)) ([b2c7dd4](https://github.com/albert-labs/albert-python/commit/b2c7dd48acf2be930a279a2d03bceb8d8520fe15))
* **parameter-groups:** accept the before and after validation operators ([#964](https://github.com/albert-labs/albert-python/issues/964)) ([307e1aa](https://github.com/albert-labs/albert-python/commit/307e1aa27faf6dd8f92872fee5cf08d0005a3bf0))
* route signed-URL storage uploads through the session transport ([#974](https://github.com/albert-labs/albert-python/issues/974)) ([116b0a6](https://github.com/albert-labs/albert-python/commit/116b0a6b8e0d8e222fcd921e6e29abda32159fda))
* **users:** skip the update call when nothing changed ([#981](https://github.com/albert-labs/albert-python/issues/981)) ([13b1539](https://github.com/albert-labs/albert-python/commit/13b15395bd0ee7c603249df9e8da3278e40b5f7d))

## [1.75.0](https://github.com/albert-labs/albert-python/compare/v1.74.0...v1.75.0) (2026-11-17)


### Features

* **inventory:** add create_many for bulk inventory creation ([#911](https://github.com/albert-labs/albert-python/issues/911)) ([2bc7d5c](https://github.com/albert-labs/albert-python/commit/2bc7d5c8ee5137a49feca23d3af79d4f8af95543))
* **sheets:** validate calculation expressions, atomic batch writes, formula guidance ([#970](https://github.com/albert-labs/albert-python/issues/970)) ([c4e5619](https://github.com/albert-labs/albert-python/commit/c4e56192b66c6ed3e7cb937e64f4cdac695ac0d8))


### Bug Fixes

* **notebooks:** parse embedded Artifact blocks ([#966](https://github.com/albert-labs/albert-python/issues/966)) ([c8f695c](https://github.com/albert-labs/albert-python/commit/c8f695c105e9f697e946719d1d95748520f37693))
* **sheets:** skip ingredient basis columns when pinning ([#952](https://github.com/albert-labs/albert-python/issues/952)) ([6149b95](https://github.com/albert-labs/albert-python/commit/6149b95dd29f8e67048f73dbae660cde291c7886))

## [1.74.0](https://github.com/albert-labs/albert-python/compare/v1.73.0...v1.74.0) (2026-11-16)


### Features

* **entity-types:** add delete_rule to remove a single rule ([#950](https://github.com/albert-labs/albert-python/issues/950)) ([a37ec42](https://github.com/albert-labs/albert-python/commit/a37ec4273eb119899241d027ad5a34215fd4aad8))


### Bug Fixes

* **sheets:** keep ordered new ingredient rows above the Total row ([#946](https://github.com/albert-labs/albert-python/issues/946)) ([7569d36](https://github.com/albert-labs/albert-python/commit/7569d366545f63088ac0e8e8c8bfd2e77a32cefe))
* **sheets:** match formulations by inventory_id only against formula columns ([#955](https://github.com/albert-labs/albert-python/issues/955)) ([e1d03c9](https://github.com/albert-labs/albert-python/commit/e1d03c96b94a09e00697dd73c87e27a0b073fd1c))


### Documentation

* **attributes:** describe wt% as a fraction in formula expressions ([#953](https://github.com/albert-labs/albert-python/issues/953)) ([b7c1483](https://github.com/albert-labs/albert-python/commit/b7c1483d1a54d3c99fc81437e987ca74a2517a24))

## [1.73.0](https://github.com/albert-labs/albert-python/compare/v1.72.1...v1.73.0) (2026-11-10)


### Features

* **locations:** add get_by_name to LocationCollection ([#935](https://github.com/albert-labs/albert-python/issues/935)) ([19760b7](https://github.com/albert-labs/albert-python/commit/19760b72126da91b75cf5c01184f8b6963e6b3e0))
* **storage_locations:** add get_by_name ([#934](https://github.com/albert-labs/albert-python/issues/934)) ([4ea2570](https://github.com/albert-labs/albert-python/commit/4ea2570a5fdf457920d5e4476c70e27375e3919b))
* **tasks:** add update_task_workflow for batch task workflow swaps ([#942](https://github.com/albert-labs/albert-python/issues/942)) ([eadf3d1](https://github.com/albert-labs/albert-python/commit/eadf3d14ea35f1ffe296c8a8c2e50953541fa72e))


### Bug Fixes

* **tasks:** resolve a block's final workflow before skipping the placeholder ([#941](https://github.com/albert-labs/albert-python/issues/941)) ([244aa59](https://github.com/albert-labs/albert-python/commit/244aa591f6b723e0e58e80081327b0678068ff7b))

## [1.72.1](https://github.com/albert-labs/albert-python/compare/v1.72.0...v1.72.1) (2026-11-10)


### Bug Fixes

* **smart-datasets:** add build_error to SmartDataset ([#947](https://github.com/albert-labs/albert-python/issues/947)) ([e17acc5](https://github.com/albert-labs/albert-python/commit/e17acc50ec412309f939f15f897e2fa8d6074c01))

## [1.72.0](https://github.com/albert-labs/albert-python/compare/v1.71.0...v1.72.0) (2026-11-09)


### Features

* **design:** model configs, stored design runs and candidates; tolerant design space reads (AIM-1368, AIM-1379) ([#919](https://github.com/albert-labs/albert-python/issues/919)) ([eb46384](https://github.com/albert-labs/albert-python/commit/eb46384e9d63d0da8b93979d5e2f74771965632b))

## [1.71.0](https://github.com/albert-labs/albert-python/compare/v1.70.1...v1.71.0) (2026-11-06)


### Features

* **tasks:** add allocate_inventory ([#933](https://github.com/albert-labs/albert-python/issues/933)) ([cba14d9](https://github.com/albert-labs/albert-python/commit/cba14d96c81c9d4c4af6fb1a7aff76964afb091c))


### Bug Fixes

* **parameter-groups:** keep repeated parameter rows on update ([#939](https://github.com/albert-labs/albert-python/issues/939)) ([74bc7e8](https://github.com/albert-labs/albert-python/commit/74bc7e8a1062927363c6f55ccfff14d1b7615019))

## [1.70.1](https://github.com/albert-labs/albert-python/compare/v1.70.0...v1.70.1) (2026-11-06)


### Bug Fixes

* **workflows:** exclude read-only interval combinations on create ([#936](https://github.com/albert-labs/albert-python/issues/936)) ([ac29c04](https://github.com/albert-labs/albert-python/commit/ac29c04c5ff8b172c19804aca47d275ced4b4f67))

## [1.70.0](https://github.com/albert-labs/albert-python/compare/v1.69.0...v1.70.0) (2026-11-06)


### Features

* **attributes:** add formula metadata for ingredient basis and calculated properties ([#925](https://github.com/albert-labs/albert-python/issues/925)) ([659b378](https://github.com/albert-labs/albert-python/commit/659b378f8e768a1d58582a9c8c5c258e3a83fac9))
* **inventory:** support cursor pagination for match_all_conditions search ([#910](https://github.com/albert-labs/albert-python/issues/910)) ([96f6226](https://github.com/albert-labs/albert-python/commit/96f6226f40a1fb384e842a0c5ece20d6750a974e))
* **sheets:** add and remove calculations on a sheet ([#929](https://github.com/albert-labs/albert-python/issues/929)) ([0c900da](https://github.com/albert-labs/albert-python/commit/0c900daa1ec55d3f2499808dc8d329df216ead99))
* **sheets:** read a sheet's calculations ([#928](https://github.com/albert-labs/albert-python/issues/928)) ([bb71de9](https://github.com/albert-labs/albert-python/commit/bb71de92dda9595db3a62d81e2f52ee33d369c20))
* **sheets:** recognise calculated property rows and ingredient basis columns ([#926](https://github.com/albert-labs/albert-python/issues/926)) ([cf2e7ad](https://github.com/albert-labs/albert-python/commit/cf2e7ad0e5cc78614b1af25d532150387acb1615))
* **tasks:** support increased interval combinations on batch tasks + migration guide ([#937](https://github.com/albert-labs/albert-python/issues/937)) ([46f6d30](https://github.com/albert-labs/albert-python/commit/46f6d304db286ca4855f7c099cf46952ff0279b5))


### Bug Fixes

* **inventory:** expose stored calculated property values ([#927](https://github.com/albert-labs/albert-python/issues/927)) ([1d22599](https://github.com/albert-labs/albert-python/commit/1d22599e9b7ad78de664314c608a3a34d8460beb))
* **sheets:** treat every successful cell save as updated ([#923](https://github.com/albert-labs/albert-python/issues/923)) ([d87f9eb](https://github.com/albert-labs/albert-python/commit/d87f9eb2ed1faf74a19ca05f7fa9fdbc4c390924))

## [1.69.0](https://github.com/albert-labs/albert-python/compare/v1.68.0...v1.69.0) (2026-11-04)


### Features

* **projects:** support updating project locations via update() ([#915](https://github.com/albert-labs/albert-python/issues/915)) ([2f11714](https://github.com/albert-labs/albert-python/commit/2f117141867d7927adae32194968ecdd026d1984))
* **projects:** support updating project_class via update() ([#914](https://github.com/albert-labs/albert-python/issues/914)) ([71aa3d9](https://github.com/albert-labs/albert-python/commit/71aa3d94e12f87d281f9d1037f5a350ef9667cdf))
* **worksheets:** create template sheets with the current endpoint ([#916](https://github.com/albert-labs/albert-python/issues/916)) ([5085233](https://github.com/albert-labs/albert-python/commit/5085233fc182c6aa734219c51e93de34927df33b))


### Bug Fixes

* **property_data:** include voided records in search by default ([#917](https://github.com/albert-labs/albert-python/issues/917)) ([e3393c2](https://github.com/albert-labs/albert-python/commit/e3393c2e7a585275a2484ccbd1f57b5aa5f3798a))

## [1.68.0](https://github.com/albert-labs/albert-python/compare/v1.67.0...v1.68.0) (2026-10-23)


### Features

* add duplicate methods for parameter groups and data templates ([#891](https://github.com/albert-labs/albert-python/issues/891)) ([3f43a8b](https://github.com/albert-labs/albert-python/commit/3f43a8b15ff7102f800c93568c6fb4f988947031))
* **custom-templates:** add workflow combination support ([#885](https://github.com/albert-labs/albert-python/issues/885)) ([9c0847e](https://github.com/albert-labs/albert-python/commit/9c0847e37232b64c7bb406e33f3bf66184a29fef))
* **localizations:** add localizations collection ([#892](https://github.com/albert-labs/albert-python/issues/892)) ([9c7a85f](https://github.com/albert-labs/albert-python/commit/9c7a85f9c751e3d887742c27029a2f29ad421aaf))
* **sheets:** inventory_id-keyed upserts in add_formulations ([#890](https://github.com/albert-labs/albert-python/issues/890)) ([ff28fb2](https://github.com/albert-labs/albert-python/commit/ff28fb2daab249448aa6a85f85c88576d3fac86a))


### Bug Fixes

* apply hidden flag on data template create and column add ([#896](https://github.com/albert-labs/albert-python/issues/896)) ([5c9b3d7](https://github.com/albert-labs/albert-python/commit/5c9b3d741f78eaf5803ae0c81dd630547e149563))
* **identifiers:** preserve wire-case UUID unit ids (ML-2039) ([#893](https://github.com/albert-labs/albert-python/issues/893)) ([b13e389](https://github.com/albert-labs/albert-python/commit/b13e3894f57666db618f5529a4d72fb8d6e377d7))


### Documentation

* remove beta chat API pages from mkdocs nav ([#894](https://github.com/albert-labs/albert-python/issues/894)) ([f1e0348](https://github.com/albert-labs/albert-python/commit/f1e0348422ae6e49e2fe45d2ca9ed1aa19a842d2))

## [1.67.0](https://github.com/albert-labs/albert-python/compare/v1.66.0...v1.67.0) (2026-10-22)


### Features

* **chats:** kind, automation_id, automation_run_id on ChatSession (AI-2307) ([#809](https://github.com/albert-labs/albert-python/issues/809)) ([28ec658](https://github.com/albert-labs/albert-python/commit/28ec658e3c73c3cd9f5530dc74595d8a1766276a))


### Bug Fixes

* **design_spaces:** call the renamed /design/spaces route (AIM-1356) ([#888](https://github.com/albert-labs/albert-python/issues/888)) ([9f507f8](https://github.com/albert-labs/albert-python/commit/9f507f86a32f0391a5163b11125ce03e39b581fe))

## [1.66.0](https://github.com/albert-labs/albert-python/compare/v1.65.0...v1.66.0) (2026-10-22)


### Features

* **collections:** stop silent data loss and no-op updates ([#862](https://github.com/albert-labs/albert-python/issues/862)) ([60bb327](https://github.com/albert-labs/albert-python/commit/60bb3278ad40652980838635288c60768e2d3186))
* **lots:** add update_many and delete_many for bulk lot operations ([#866](https://github.com/albert-labs/albert-python/issues/866)) ([88928b9](https://github.com/albert-labs/albert-python/commit/88928b906326968e7364dd0f845f51314439501a))
* **property_data:** exclude voided records from search by default ([#858](https://github.com/albert-labs/albert-python/issues/858)) ([8042bea](https://github.com/albert-labs/albert-python/commit/8042bea15d5d2f8a9744e3bf99bd3143bf414498))
* **search:** add cursor pagination to lift the 10k search result cap ([#851](https://github.com/albert-labs/albert-python/issues/851)) ([31ccb47](https://github.com/albert-labs/albert-python/commit/31ccb47ba3720a3d7b98904224c81d3585d693c4))
* **session:** retry throttled calls and apply a default timeout ([#865](https://github.com/albert-labs/albert-python/issues/865)) ([30c3a21](https://github.com/albert-labs/albert-python/commit/30c3a2132ca41de92094c24a6cabda6d70ee1a6a))
* **sheets:** add Row.rename for blank, group header, and task rows ([#875](https://github.com/albert-labs/albert-python/issues/875)) ([5f6aca9](https://github.com/albert-labs/albert-python/commit/5f6aca9f979697806bc1d3f9c340fd6344772464))
* **sheets:** add Row.replace_inventory to swap a row's inventory item ([#874](https://github.com/albert-labs/albert-python/issues/874)) ([5162ccc](https://github.com/albert-labs/albert-python/commit/5162ccc8cb96df13762a6d5036a689213f1c965e))
* **sheets:** add Sheet.get_app_rows for reading app calculation values ([#873](https://github.com/albert-labs/albert-python/issues/873)) ([033e71c](https://github.com/albert-labs/albert-python/commit/033e71c6dcd9e25308d62dd92fc15008f174bfa1))
* **sheets:** add Sheet.move_rows for reordering rows within a Design ([#872](https://github.com/albert-labs/albert-python/issues/872)) ([8f59814](https://github.com/albert-labs/albert-python/commit/8f59814416c1a00f8db8a0ee3a9b146fe68961fb))
* **sheets:** batch ingredient row creation and add bulk add_formulations ([#861](https://github.com/albert-labs/albert-python/issues/861)) ([24f5929](https://github.com/albert-labs/albert-python/commit/24f5929684c21bfaf6f18b0cd26e738b847e06d1))
* **tasks:** support the ReactionBatch task category ([#869](https://github.com/albert-labs/albert-python/issues/869)) ([ac127ec](https://github.com/albert-labs/albert-python/commit/ac127ec2035292b5ef4990484d86843f32779e21))
* **worksheets:** add delete_sheet and reactivate_sheet methods ([#871](https://github.com/albert-labs/albert-python/issues/871)) ([abe2ad0](https://github.com/albert-labs/albert-python/commit/abe2ad05dfaf2145dd743ca6c17f890586d25b6e))


### Bug Fixes

* **auth:** respect login timeout in from_sso and raise clear timeout error ([#870](https://github.com/albert-labs/albert-python/issues/870)) ([17d47aa](https://github.com/albert-labs/albert-python/commit/17d47aa12f5d159efce32781b6d469bf2431a35d))
* **design_spaces:** keep the constraint type when serializing operations ([#876](https://github.com/albert-labs/albert-python/issues/876)) ([4ce611e](https://github.com/albert-labs/albert-python/commit/4ce611e4005f7ea6c9ace978c70976812e34b02e))
* **design:** use v4 API prefix for design runs and design spaces ([#882](https://github.com/albert-labs/albert-python/issues/882)) ([e05bde5](https://github.com/albert-labs/albert-python/commit/e05bde5f90df47e631f6eb9fe2fc21fc5b72bb49))
* **resources:** preserve extra page_context keys on ChatMessage ([#881](https://github.com/albert-labs/albert-python/issues/881)) ([e6bc190](https://github.com/albert-labs/albert-python/commit/e6bc190617ef9d8ebfbbff8997e64380f5f92874))
* **warnings:** attribute SDK warnings to the caller's line ([#884](https://github.com/albert-labs/albert-python/issues/884)) ([5868297](https://github.com/albert-labs/albert-python/commit/5868297afb875f0d32c66ffad157d66c4fc726c7))
* **warnings:** replace hardcoded stacklevel with find_stack_level ([#887](https://github.com/albert-labs/albert-python/issues/887)) ([6f1c613](https://github.com/albert-labs/albert-python/commit/6f1c61321ecafa31c9bcc16f3e6887b66bca1d2e))


### Documentation

* **resources:** remove malformed "See Also" fragments from attribute docstrings ([#878](https://github.com/albert-labs/albert-python/issues/878)) ([53b6570](https://github.com/albert-labs/albert-python/commit/53b6570290732507dc807dd63f913f093b655758))

## [1.65.0](https://github.com/albert-labs/albert-python/compare/v1.64.1...v1.65.0) (2026-10-21)


### Features

* **design_spaces:** add DesignSpaceCollection and resource models ([#847](https://github.com/albert-labs/albert-python/issues/847)) ([083fdd9](https://github.com/albert-labs/albert-python/commit/083fdd9ceeacf6c2d08222e4eb530349ecd1a490))
* **tasks:** enforce unassigned tasks start Unclaimed on create ([#808](https://github.com/albert-labs/albert-python/issues/808)) ([fd56ad3](https://github.com/albert-labs/albert-python/commit/fd56ad360a88c38a00e3487e872b50520b46ddaa))


### Bug Fixes

* **inventory:** support the Reaction inventory category ([#867](https://github.com/albert-labs/albert-python/issues/867)) ([13a4bd1](https://github.com/albert-labs/albert-python/commit/13a4bd1177e29505742d39566d4c1c8cf6dd7d88))
* **resources:** accept null values for cleared custom metadata fields ([#855](https://github.com/albert-labs/albert-python/issues/855)) ([c1ed502](https://github.com/albert-labs/albert-python/commit/c1ed502df9dd6cbdaee4d5e6251f4596b191efd3))


### Documentation

* **collections:** document metadata_filters shape on search methods ([#856](https://github.com/albert-labs/albert-python/issues/856)) ([c0b9d4e](https://github.com/albert-labs/albert-python/commit/c0b9d4e2c4c14611e53a48d1efbfb8f9b296a619))
* **users:** clarify locations filter expects location names ([#857](https://github.com/albert-labs/albert-python/issues/857)) ([ac857a8](https://github.com/albert-labs/albert-python/commit/ac857a8115db05d79f609637b383858635a87034))

## [1.64.1](https://github.com/albert-labs/albert-python/compare/v1.64.0...v1.64.1) (2026-10-20)


### Bug Fixes

* **ci:** unbreak docs deploy and publish lambda layers on release ([#852](https://github.com/albert-labs/albert-python/issues/852)) ([098927e](https://github.com/albert-labs/albert-python/commit/098927e8058280ed485a8bec62e6c17a1f3e6b3a))
* **sheets:** populate inventory_id on added formulation columns ([#860](https://github.com/albert-labs/albert-python/issues/860)) ([8df45e8](https://github.com/albert-labs/albert-python/commit/8df45e8a2c38bc54c439315c5aebe6980aa5983e))

## [1.64.0](https://github.com/albert-labs/albert-python/compare/v1.63.0...v1.64.0) (2026-10-16)


### Features

* **inventory:** support creating Formula inventory items ([#829](https://github.com/albert-labs/albert-python/issues/829)) ([a23eb30](https://github.com/albert-labs/albert-python/commit/a23eb3029e2d57d1473b68267c708b756ba36fc7))
* **lots:** warn when ALL transfer targets the current storage location ([#846](https://github.com/albert-labs/albert-python/issues/846)) ([9534b60](https://github.com/albert-labs/albert-python/commit/9534b60e2e49ffe6fb8c0715951b55ba4f12007a))
* **tasks:** block inventory exclusions ("masks") — worked example ([#832](https://github.com/albert-labs/albert-python/issues/832)) ([a5125dc](https://github.com/albert-labs/albert-python/commit/a5125dc829eac4518cf1db4a31b4e7d710b73000))


### Bug Fixes

* **collections:** chunk /ids lookups for targets, attributes, and pricings ([#844](https://github.com/albert-labs/albert-python/issues/844)) ([efd7d44](https://github.com/albert-labs/albert-python/commit/efd7d4456d0321e1373428b1bd600b7ea8ee6c37))
* **property_data:** relax parameterGroupId validation on search results ([#843](https://github.com/albert-labs/albert-python/issues/843)) ([2c1206b](https://github.com/albert-labs/albert-python/commit/2c1206ba44ba3eeebc17bdb738c195d534cc6e17))
* **resources:** emit a single DeprecationWarning for deprecated aliases ([#850](https://github.com/albert-labs/albert-python/issues/850)) ([1c5bd7b](https://github.com/albert-labs/albert-python/commit/1c5bd7bce8a1f7ca8fa9230da810617cb1420007))


### Documentation

* **attributes:** promote attributes from beta to GA ([#849](https://github.com/albert-labs/albert-python/issues/849)) ([0b21ae0](https://github.com/albert-labs/albert-python/commit/0b21ae0c0f30660d91c2902793afd7005241a0a3))

## [1.63.0](https://github.com/albert-labs/albert-python/compare/v1.62.0...v1.63.0) (2026-10-15)


### Features

* **design_runs:** add v4 design runs collection alongside v3 (AIM-1370) ([#842](https://github.com/albert-labs/albert-python/issues/842)) ([ad1824a](https://github.com/albert-labs/albert-python/commit/ad1824abbd343fe8406261323209ec209a85aec4))
* **lots:** add from_on_hand filter to lots search ([#839](https://github.com/albert-labs/albert-python/issues/839)) ([f88fcf1](https://github.com/albert-labs/albert-python/commit/f88fcf17aaee7cee261ac1284bffc4031e5170c3))


### Bug Fixes

* **add_formulation:** new inventory row and locked formula columns ([#837](https://github.com/albert-labs/albert-python/issues/837)) ([efcf381](https://github.com/albert-labs/albert-python/commit/efcf3812e2ba4fad8c359d9057e60bc3bac92b76))
* **collections:** support metadata scalar/list cardinality changes ([#838](https://github.com/albert-labs/albert-python/issues/838)) ([c2cdd8c](https://github.com/albert-labs/albert-python/commit/c2cdd8cd60ecd781dd33c30b301e00d4833552a1))
* **tags:** resolve and deduplicate tags on create and update ([#835](https://github.com/albert-labs/albert-python/issues/835)) ([d09fac2](https://github.com/albert-labs/albert-python/commit/d09fac2e1cb887f190b8500f30110c1b630497a5))

## [1.62.0](https://github.com/albert-labs/albert-python/compare/v1.61.0...v1.62.0) (2026-10-09)


### Features

* **batch_data:** add missing batch data collection methods ([#827](https://github.com/albert-labs/albert-python/issues/827)) ([d3ad1b5](https://github.com/albert-labs/albert-python/commit/d3ad1b5c334e78f5b2022eaa13ff0a3fc1841b2d))
* **instructions:** add support for advanced batch instructions. ([#822](https://github.com/albert-labs/albert-python/issues/822)) ([2298570](https://github.com/albert-labs/albert-python/commit/22985709e9d8ca670f3c9a3bf85ffab01cca350e))
* **inventory:** add reactivate for deleted inventory items ([#817](https://github.com/albert-labs/albert-python/issues/817)) ([f4cfbc0](https://github.com/albert-labs/albert-python/commit/f4cfbc0becad39c0b89e02e272037e2047c1c824))
* **inventory:** batch tag and company updates in update/update_many ([#831](https://github.com/albert-labs/albert-python/issues/831)) ([586220e](https://github.com/albert-labs/albert-python/commit/586220e35ee3b9fe07080ed5929945e8b0b1b177))
* **projects:** add reference formula designations ([#810](https://github.com/albert-labs/albert-python/issues/810)) ([b053f4a](https://github.com/albert-labs/albert-python/commit/b053f4a90a6e453b67138e6812d5d038d3679942))
* **tasks:** support dual-flow v1/v2 payloads in import_results and TaskMetadata ([#811](https://github.com/albert-labs/albert-python/issues/811)) ([#819](https://github.com/albert-labs/albert-python/issues/819)) ([e0c6dd2](https://github.com/albert-labs/albert-python/commit/e0c6dd2d057c19534669dfbcba1114b8c9dfe1e1))
* **views:** add ViewCollection for saved grid views ([#821](https://github.com/albert-labs/albert-python/issues/821)) ([9cdee52](https://github.com/albert-labs/albert-python/commit/9cdee52c7cbd5256a0f67eaac9e98a7ec2b1399d))


### Bug Fixes

* **property_data:** patch image cells on filled trials ([#818](https://github.com/albert-labs/albert-python/issues/818)) ([591e44d](https://github.com/albert-labs/albert-python/commit/591e44de696632611f09f41da3675d118b9f5a42))
* **sheets:** scope update_cells baseline reads to the patched design ([#830](https://github.com/albert-labs/albert-python/issues/830)) ([ca2ee3f](https://github.com/albert-labs/albert-python/commit/ca2ee3fe77e12c508f8fc907e8ec4584ff57d5f9))


### Documentation

* clarify unpacked totals, mass storage units and label template updates ([#828](https://github.com/albert-labs/albert-python/issues/828)) ([8f06c45](https://github.com/albert-labs/albert-python/commit/8f06c450c6c48e29b068bd1fcbbc83cb80d59d6e))
* codify recurring PR-review patterns in agent guidance ([#824](https://github.com/albert-labs/albert-python/issues/824)) ([2bd1082](https://github.com/albert-labs/albert-python/commit/2bd1082d6407da9ba86272f0a5df4666442cfb93))

## [1.61.0](https://github.com/albert-labs/albert-python/compare/v1.60.0...v1.61.0) (2026-10-05)


### Features

* **projects:** add star, unstar and get_starred for starred projects ([#801](https://github.com/albert-labs/albert-python/issues/801)) ([843c921](https://github.com/albert-labs/albert-python/commit/843c921441baca474ffa7da6354f13602d1de4db))


### Bug Fixes

* **sheets:** use multi-task endpoint in add_task_row ([#813](https://github.com/albert-labs/albert-python/issues/813)) ([58f0ce5](https://github.com/albert-labs/albert-python/commit/58f0ce5851c620a43a7aaa99448dbbfd7f0070ed))


### Documentation

* **tasks:** clarify create vs create_with_combinations for increased intervals ([#815](https://github.com/albert-labs/albert-python/issues/815)) ([69f41ca](https://github.com/albert-labs/albert-python/commit/69f41ca5ac53b40e4531cb8eb13e780bfe1530db))

## [1.60.0](https://github.com/albert-labs/albert-python/compare/v1.59.1...v1.60.0) (2026-10-01)


### Features

* **property_data:** add curve data read-back for tasks and template examples ([#800](https://github.com/albert-labs/albert-python/issues/800)) ([d3518e1](https://github.com/albert-labs/albert-python/commit/d3518e1783838b0788eafc671023f1e3aadb5cc7))


### Bug Fixes

* **ci:** run lambda layer publish jobs on release tag pipelines ([#804](https://github.com/albert-labs/albert-python/issues/804)) ([4312776](https://github.com/albert-labs/albert-python/commit/4312776ed54a40e739f3f74e0ff8a126ff1f359f))
* **parametergroups:** row-delete attribute, null guard, public class ([#776](https://github.com/albert-labs/albert-python/issues/776)) ([0f496dd](https://github.com/albert-labs/albert-python/commit/0f496ddd96432af922c43cd06470ba07ee051835))
* send enum values when switching a data column to enum ([#812](https://github.com/albert-labs/albert-python/issues/812)) ([63b3be0](https://github.com/albert-labs/albert-python/commit/63b3be07b2fced021c42b742aabd5c2d6acc9091))
* **tasks:** mirror parent_id to Project body on create when absent ([#574](https://github.com/albert-labs/albert-python/issues/574)) ([262e468](https://github.com/albert-labs/albert-python/commit/262e468326597e9e47093b3c8c5d6f6db5383955))
* **teams:** split multi-member update ops into per-member requests ([#778](https://github.com/albert-labs/albert-python/issues/778)) ([17f37c5](https://github.com/albert-labs/albert-python/commit/17f37c571d452e730d802f180f73ac55ace96b3a))


### Reverts

* **ci:** keep lambda layer publishing manual-only ([#804](https://github.com/albert-labs/albert-python/issues/804)) ([#807](https://github.com/albert-labs/albert-python/issues/807)) ([2fe3c6d](https://github.com/albert-labs/albert-python/commit/2fe3c6d0c187695b9dd045ec36e69b2eea8c545a))

## [1.59.1](https://github.com/albert-labs/albert-python/compare/v1.59.0...v1.59.1) (2026-09-30)


### Bug Fixes

* **propertydata:** property data audit fixes (SDK-160) ([#780](https://github.com/albert-labs/albert-python/issues/780)) ([88aa99f](https://github.com/albert-labs/albert-python/commit/88aa99ff38f71c1e0d5a050ede0131c3323ced67))
* **sds:** hide field options that come back as an empty list ([#802](https://github.com/albert-labs/albert-python/issues/802)) ([c9c7884](https://github.com/albert-labs/albert-python/commit/c9c7884a20e5cad7f8f5f6df074710d7d2046d6e))


### Documentation

* **batch_data:** put lotId on the add datum so the lot links ([#803](https://github.com/albert-labs/albert-python/issues/803)) ([52cfadc](https://github.com/albert-labs/albert-python/commit/52cfadc3ae85cda1c007de55e7843461caf2a565))
* fix inventory update Notes and pinned docstring violations ([#796](https://github.com/albert-labs/albert-python/issues/796)) ([e294ba4](https://github.com/albert-labs/albert-python/commit/e294ba4383dfe56d9e25bc0b9e2933648df4e413))

## [1.59.0](https://github.com/albert-labs/albert-python/compare/v1.58.0...v1.59.0) (2026-09-25)


### Features

* **core:** typed exceptions for 409/412/415/428 ([#772](https://github.com/albert-labs/albert-python/issues/772)) ([0343dbe](https://github.com/albert-labs/albert-python/commit/0343dbeb86ab6c7fb1d8ef134c9fb8ee342f6975))


### Bug Fixes

* **chat:** send required sequence on create, default exact_match=True ([#773](https://github.com/albert-labs/albert-python/issues/773)) ([498105e](https://github.com/albert-labs/albert-python/commit/498105ef2eaf90678d871bf5004107ee99dd0ee3))
* **collections:** small correctness and docstring sweep (SDK-169) ([#785](https://github.com/albert-labs/albert-python/issues/785)) ([2dd62a8](https://github.com/albert-labs/albert-python/commit/2dd62a8e06c8f0625bf33d0e13a29d6bf92aa9df))
* **core:** async HTTP errors carry .response and request body ([#794](https://github.com/albert-labs/albert-python/issues/794)) ([9f1b399](https://github.com/albert-labs/albert-python/commit/9f1b3992d03a3eb7e34346ff87040a843ddcf1cd))
* **core:** surface partial-success failures and skipped items ([#771](https://github.com/albert-labs/albert-python/issues/771)) ([6cd9101](https://github.com/albert-labs/albert-python/commit/6cd910124663c3703bfc797a0b2500e4a59f52b9))
* **lots:** parent_category alias and numeric patch encoding ([#774](https://github.com/albert-labs/albert-python/issues/774)) ([5daa67b](https://github.com/albert-labs/albert-python/commit/5daa67b0c06870088cf49d08ea6e25398ebb016d))
* **models:** SDK-163 misc model and validator fixes ([#777](https://github.com/albert-labs/albert-python/issues/777)) ([2e2d7b7](https://github.com/albert-labs/albert-python/commit/2e2d7b7df5c668d286b90cc8d3838024b283e19d))
* **notebooks:** copy ACL alias, template_id, Office/report blocks ([#781](https://github.com/albert-labs/albert-python/issues/781)) ([73f1b41](https://github.com/albert-labs/albert-python/commit/73f1b4108d872c12db8221060264055934782c07))
* **patch:** stop unset tags wiping tags; skip unchanged entity type custom_fields ([#792](https://github.com/albert-labs/albert-python/issues/792)) ([32e26e5](https://github.com/albert-labs/albert-python/commit/32e26e57c4191c2d4f83db4c3ac295cc998044f3))
* **projects:** TaskConfig aliases, restricted class, metadata guard ([#775](https://github.com/albert-labs/albert-python/issues/775)) ([c505f85](https://github.com/albert-labs/albert-python/commit/c505f85843b939b5f943c4c995932c337e5475f9))
* **resources:** session propagation, Tags alias conversion, hydrate guard ([#793](https://github.com/albert-labs/albert-python/issues/793)) ([9337f11](https://github.com/albert-labs/albert-python/commit/9337f1165f54557ac3f255b484112b71141f11cc))
* **sheets:** stop cellFormat delete diffs and restore on failed clear ([#789](https://github.com/albert-labs/albert-python/issues/789)) ([5b37c4b](https://github.com/albert-labs/albert-python/commit/5b37c4bf49219fbad08628ca4b8b58b0fb06eb81))
* **substance_v4:** add missing JP, EU, US and DE regulatory fields ([#788](https://github.com/albert-labs/albert-python/issues/788)) ([1a8149d](https://github.com/albert-labs/albert-python/commit/1a8149da51bd5568d416d5534daa6bf1717a800a))
* **substances:** v3 doc/field types; v4 metadata patch + paginator ([#782](https://github.com/albert-labs/albert-python/issues/782)) ([4d51bde](https://github.com/albert-labs/albert-python/commit/4d51bde388706852c5fc5155020e9b91c0a732b2))
* **tasks:** Block model fixes, delete() delay param, doc cleanups ([#779](https://github.com/albert-labs/albert-python/issues/779)) ([3a8441f](https://github.com/albert-labs/albert-python/commit/3a8441fc1acec7e7b38dcb7fb9e4fd61c9ad7c2e))
* **workflows:** gate shortName to Special params, surface facets ([#783](https://github.com/albert-labs/albert-python/issues/783)) ([a3c203b](https://github.com/albert-labs/albert-python/commit/a3c203bc6bf360a9cc1674508ee590ae984b7e82))

## [1.58.0](https://github.com/albert-labs/albert-python/compare/v1.57.1...v1.58.0) (2026-09-24)


### Features

* **inventory:** add update_many for bulk inventory updates ([#762](https://github.com/albert-labs/albert-python/issues/762)) ([813338e](https://github.com/albert-labs/albert-python/commit/813338efcbf8d664963d5f962722b637d3743a22))
* **inventory:** add volume-based ingredients and lots support ([#746](https://github.com/albert-labs/albert-python/issues/746)) ([4303120](https://github.com/albert-labs/albert-python/commit/43031200d1077a702858ff124fda1b18db192709))
* **parameters:** add get_by_ids for bulk parameter fetch ([#767](https://github.com/albert-labs/albert-python/issues/767)) ([f9d41e4](https://github.com/albert-labs/albert-python/commit/f9d41e4674c1d1046f4c7b4259a870d8f7146e40))
* **projects:** add reactivate method for soft-deleted projects ([#758](https://github.com/albert-labs/albert-python/issues/758)) ([80f5166](https://github.com/albert-labs/albert-python/commit/80f5166bf44dab73f57afaca168c5f4338fc7d4b))
* **sheets:** add bulk column and row operations ([#763](https://github.com/albert-labs/albert-python/issues/763)) ([d5b1497](https://github.com/albert-labs/albert-python/commit/d5b149799f6f67def4215c9dd6206a375c5deb70))
* **tasks:** add add_blocks for bulk block attachment ([#761](https://github.com/albert-labs/albert-python/issues/761)) ([20fc104](https://github.com/albert-labs/albert-python/commit/20fc10405a071cbde5a9a5bab640334478f7962b))
* **tasks:** add create_many for bulk task creation ([#760](https://github.com/albert-labs/albert-python/issues/760)) ([24fe631](https://github.com/albert-labs/albert-python/commit/24fe631450f50fddb5aba1b429433093f97b4e35))


### Bug Fixes

* **collections:** align get_by_ids chunk sizes with endpoint limits ([#766](https://github.com/albert-labs/albert-python/issues/766)) ([6517804](https://github.com/albert-labs/albert-python/commit/6517804238e3536dee92300976a4e1ebb0cf1a23))
* property data ([#756](https://github.com/albert-labs/albert-python/issues/756)) ([9bb004f](https://github.com/albert-labs/albert-python/commit/9bb004f767d66da3a0b32e199727171624751b30))
* **storage_locations:** construct get_all rows directly when hydrated ([#768](https://github.com/albert-labs/albert-python/issues/768)) ([642bfdb](https://github.com/albert-labs/albert-python/commit/642bfdbe7477a5142e1ca7b77c698c2da46d982b))
* **workflows:** construct create() results directly from response ([#765](https://github.com/albert-labs/albert-python/issues/765)) ([925b444](https://github.com/albert-labs/albert-python/commit/925b4440119e4f04597196a5a97ef05146dcf8fa))


### Documentation

* document the release-please release process in CONTRIBUTING ([#770](https://github.com/albert-labs/albert-python/issues/770)) ([14c2030](https://github.com/albert-labs/albert-python/commit/14c2030e2cefd198d706918ae2198f37b19a42db))
* replace Albert Invent with Albert and fix list rendering ([#752](https://github.com/albert-labs/albert-python/issues/752)) ([c0b9a6a](https://github.com/albert-labs/albert-python/commit/c0b9a6a96a39e38f43a10639498f16c0bad29fbb))
* **workflows:** clarify sequence fields are read-only on create ([#673](https://github.com/albert-labs/albert-python/issues/673)) ([6559311](https://github.com/albert-labs/albert-python/commit/6559311e98b9aa9f6a51dd4ecdf6075b16af7dda))

## [1.57.1](https://github.com/albert-labs/albert-python/compare/v1.57.0...v1.57.1) (2026-09-21)


### Bug Fixes

* add missing FORMULAS member to SpecialParameterType (ML-1611) ([#747](https://github.com/albert-labs/albert-python/issues/747)) ([3b4559f](https://github.com/albert-labs/albert-python/commit/3b4559ff0cc0dfce5406dc370c270ee0645d1e9a))

## [1.57.0](https://github.com/albert-labs/albert-python/compare/v1.56.0...v1.57.0) (2026-09-21)


### Features

* **intervals:** support increased intervals ([#728](https://github.com/albert-labs/albert-python/issues/728)) ([658096f](https://github.com/albert-labs/albert-python/commit/658096f01bb80dcc645d0a9ad56edcbe46871b72))


### Bug Fixes

* **reports:** strip ALB# qualifier from report IDs in URL paths ([#741](https://github.com/albert-labs/albert-python/issues/741)) ([eb0437c](https://github.com/albert-labs/albert-python/commit/eb0437c3deefc9246cd2ecdbf4e05045b0cb6da3))

## [1.56.0](https://github.com/albert-labs/albert-python/compare/v1.55.0...v1.56.0) (2026-09-18)


### Features

* **client:** support caller-supplied default headers on both sessions ([#740](https://github.com/albert-labs/albert-python/issues/740)) ([27998f6](https://github.com/albert-labs/albert-python/commit/27998f674d7eb3104504ccb40b707ba4ac0f1d06))


### Bug Fixes

* **activities:** expose actor details in activity search and feed items ([#738](https://github.com/albert-labs/albert-python/issues/738)) ([7356d1c](https://github.com/albert-labs/albert-python/commit/7356d1c1dce9fbf1d445593ece1394e9277caa4e))

## [1.55.0](https://github.com/albert-labs/albert-python/compare/v1.54.0...v1.55.0) (2026-09-16)


### Features

* **parameters:** add SpecialParameterType enum and special_type field to ParameterValue and TargetParameter ([#735](https://github.com/albert-labs/albert-python/issues/735)) ([c479fbe](https://github.com/albert-labs/albert-python/commit/c479fbe356a4197c1f8b112018acfe7bd51ecaf4))

## [1.54.0](https://github.com/albert-labs/albert-python/compare/v1.53.0...v1.54.0) (2026-09-16)


### Features

* **chats:** add permissionActions to ChatMessage (AI-1832) ([#736](https://github.com/albert-labs/albert-python/issues/736)) ([ee27511](https://github.com/albert-labs/albert-python/commit/ee275118f7a27fb7f7ec44ea94ab34edd0495375))
* **users:** add delete method ([#733](https://github.com/albert-labs/albert-python/issues/733)) ([8779c41](https://github.com/albert-labs/albert-python/commit/8779c416c6f82260b62117ed95ffa39c641da096))

## [1.53.0](https://github.com/albert-labs/albert-python/compare/v1.52.0...v1.53.0) (2026-09-10)


### Features

* **notebooks:** add search for notebook block content ([#721](https://github.com/albert-labs/albert-python/issues/721)) ([7b5fd67](https://github.com/albert-labs/albert-python/commit/7b5fd67581e72a935e6e9e10a45b5fcd61616489))
* **product_design:** add search support ([#726](https://github.com/albert-labs/albert-python/issues/726)) ([4a3463f](https://github.com/albert-labs/albert-python/commit/4a3463f84171d6ae309ffca8a0820e8a55c94010))
* **reports:** add search support ([#723](https://github.com/albert-labs/albert-python/issues/723)) ([b335724](https://github.com/albert-labs/albert-python/commit/b33572420d51a4f35148ee1c10f492515a78fae3))
* **synthesis:** add search support ([#722](https://github.com/albert-labs/albert-python/issues/722)) ([98df8fa](https://github.com/albert-labs/albert-python/commit/98df8fa027d4d44c0fc92c4ac2ed488e74cd1632))
* **teams:** add search support ([#725](https://github.com/albert-labs/albert-python/issues/725)) ([dfb1d4a](https://github.com/albert-labs/albert-python/commit/dfb1d4aa21acfa1927db4ec0735c01d4b7f9b7b3))
* **worksheets:** add search support ([#724](https://github.com/albert-labs/albert-python/issues/724)) ([a4c72a0](https://github.com/albert-labs/albert-python/commit/a4c72a08dab17c0591a42076ac33c1e862dee575))

## [1.52.0](https://github.com/albert-labs/albert-python/compare/v1.51.0...v1.52.0) (2026-09-09)


### Features

* **data_columns:** add search support ([#720](https://github.com/albert-labs/albert-python/issues/720)) ([b2d7ded](https://github.com/albert-labs/albert-python/commit/b2d7ded6b0380b5a8987fabb30a9d68cf0862145))
* **sheets:** add reorder_columns for worksheet column order ([#714](https://github.com/albert-labs/albert-python/issues/714)) ([605e049](https://github.com/albert-labs/albert-python/commit/605e04968f5ed88aee9a75c27e1c7c9b0475aa6a))


### Bug Fixes

* **property_data:** force text/csv on curve CSV uploads ([#730](https://github.com/albert-labs/albert-python/issues/730)) ([6cd6ac0](https://github.com/albert-labs/albert-python/commit/6cd6ac0fec8c0e808677ac49100f34791e20a80a))

## [1.51.0](https://github.com/albert-labs/albert-python/compare/v1.50.0...v1.51.0) (2026-09-02)


### Features

* **workflows:** add search method ([#694](https://github.com/albert-labs/albert-python/issues/694)) ([1b2f1e9](https://github.com/albert-labs/albert-python/commit/1b2f1e92a6932f1a730eb1c6f49529963f35fb25))


### Bug Fixes

* **lots:** include external_barcode_id in update patch ([#716](https://github.com/albert-labs/albert-python/issues/716)) ([a36e2a1](https://github.com/albert-labs/albert-python/commit/a36e2a11d2f17c0e32066124de0180fcfd4dc98d))

## [1.50.0](https://github.com/albert-labs/albert-python/compare/v1.49.0...v1.50.0) (2026-08-31)


### Features

* **sds:** model the remaining optional SDSRequest fields ([#711](https://github.com/albert-labs/albert-python/issues/711)) ([c3d1d4a](https://github.com/albert-labs/albert-python/commit/c3d1d4a4b4032cbbf5650346339bf10805386b84))


### Bug Fixes

* **sheets:** default new formula columns to rightOf last column ([#713](https://github.com/albert-labs/albert-python/issues/713)) ([cc4a64b](https://github.com/albert-labs/albert-python/commit/cc4a64b98d37adb656304de7a75fcf435a7b642e))

## [1.49.0](https://github.com/albert-labs/albert-python/compare/v1.48.0...v1.49.0) (2026-08-27)


### Features

* **sheets:** Sheet.add_task_row + batch lot-assignment docstring fixes (Ask Albert SDK follow-up [#2](https://github.com/albert-labs/albert-python/issues/2)) ([#705](https://github.com/albert-labs/albert-python/issues/705)) ([d3c7898](https://github.com/albert-labs/albert-python/commit/d3c7898e0fc65288f3141d362aef9108112b0708))

## [1.48.0](https://github.com/albert-labs/albert-python/compare/v1.47.2...v1.48.0) (2026-08-27)


### Features

* **data_templates:** add get_document_version_history method ([#706](https://github.com/albert-labs/albert-python/issues/706)) ([4840b76](https://github.com/albert-labs/albert-python/commit/4840b76b99901675933b07411a0550c66af00f0c))
* **design_runs:** add per-run objective weights ([#710](https://github.com/albert-labs/albert-python/issues/710)) ([3114416](https://github.com/albert-labs/albert-python/commit/3114416ecbc4462800b46a53f18abfdce38bd1e2))


### Bug Fixes

* **ci:** restore [@claude](https://github.com/claude) interactive mode in Claude Code workflow ([#708](https://github.com/albert-labs/albert-python/issues/708)) ([368fc30](https://github.com/albert-labs/albert-python/commit/368fc30211a9f33262104a17a7b3cf9bdcb5d245))
* **substances_v4:** align search docs with search_key precedence ([#707](https://github.com/albert-labs/albert-python/issues/707)) ([397eefb](https://github.com/albert-labs/albert-python/commit/397eefbcea645ca2ba711cd086299461c8ceeaea))

## [1.47.2](https://github.com/albert-labs/albert-python/compare/v1.47.1...v1.47.2) (2026-08-21)


### Bug Fixes

* **storage_locations:** add name-only StorageLocationFilter for inventory search ([#699](https://github.com/albert-labs/albert-python/issues/699)) ([dd4fb44](https://github.com/albert-labs/albert-python/commit/dd4fb440ca440cd868cf65fcbdd54a8a6efecd8c))


### Documentation

* **storage_locations:** clarify StorageLocationFilter name wording ([#704](https://github.com/albert-labs/albert-python/issues/704)) ([4002571](https://github.com/albert-labs/albert-python/commit/40025711374375fd3bbf2aa78f35eddf3e3b914a))

## [1.47.1](https://github.com/albert-labs/albert-python/compare/v1.47.0...v1.47.1) (2026-08-21)


### Bug Fixes

* **property_data:** recalculate columns on task property upsert ([#693](https://github.com/albert-labs/albert-python/issues/693)) ([f486dcc](https://github.com/albert-labs/albert-python/commit/f486dcc846d067aa95b33e7104c38201a3400898))
* speed the test suite and harden fixtures for staging ([#702](https://github.com/albert-labs/albert-python/issues/702)) ([410a959](https://github.com/albert-labs/albert-python/commit/410a9590b840b3a944b5dc7debba5997bfc7f63c))

## [1.47.0](https://github.com/albert-labs/albert-python/compare/v1.46.0...v1.47.0) (2026-08-20)


### Features

* **sds:** add generate_sds for formula inventory items ([#689](https://github.com/albert-labs/albert-python/issues/689)) ([95bbde2](https://github.com/albert-labs/albert-python/commit/95bbde2c49956e403b706d59662ce1b50ccf8e31))


### Bug Fixes

* column unpinning in sheet ([#696](https://github.com/albert-labs/albert-python/issues/696)) ([4036f7f](https://github.com/albert-labs/albert-python/commit/4036f7ffee8e1ee9172998405925f0918acbf872))

## [1.46.0](https://github.com/albert-labs/albert-python/compare/v1.45.0...v1.46.0) (2026-08-18)


### Features

* **collections:** add missing search filters for attributes and btinsight ([#684](https://github.com/albert-labs/albert-python/issues/684)) ([d269e60](https://github.com/albert-labs/albert-python/commit/d269e604d5d7511932d11edb38fc5ea44564f0aa))
* **collections:** add missing search filters for data templates and parameter groups ([#685](https://github.com/albert-labs/albert-python/issues/685)) ([0a20d70](https://github.com/albert-labs/albert-python/commit/0a20d709f4140ad6e0720f5cb05ed2657db0451a))
* **collections:** add missing search filters for projects and users ([#683](https://github.com/albert-labs/albert-python/issues/683)) ([53bca03](https://github.com/albert-labs/albert-python/commit/53bca03ddda860889d166c2c28b9e328eb3a3de6))
* **collections:** add missing search filters for substance v4 and property data ([#687](https://github.com/albert-labs/albert-python/issues/687)) ([37a87ac](https://github.com/albert-labs/albert-python/commit/37a87ac9516f779780dc6eb152762d213fb31ec5))
* **collections:** add missing search filters for tasks and lots ([#686](https://github.com/albert-labs/albert-python/issues/686)) ([4d89e71](https://github.com/albert-labs/albert-python/commit/4d89e71ad012f3d0b189ece442e9819011b6dbfd))
* **inventory:** add missing search filters for parity with API ([#688](https://github.com/albert-labs/albert-python/issues/688)) ([203397c](https://github.com/albert-labs/albert-python/commit/203397cc68902a4dc83c561b064e7f79c56df4c5))


### Bug Fixes

* **hazards:** support model-selected symbol status ([#670](https://github.com/albert-labs/albert-python/issues/670)) ([9054239](https://github.com/albert-labs/albert-python/commit/90542392d1834749949ef874cc9424a38c020842))
* keep substance ids and region-scoped fields the substance v4 API returns ([#691](https://github.com/albert-labs/albert-python/issues/691)) ([e55cbae](https://github.com/albert-labs/albert-python/commit/e55cbaeb4dec2ae9afb6b3bf76cb6cc57866e059))
* **property_data:** use correct search wire keys for lot and taskCreatedby ([#682](https://github.com/albert-labs/albert-python/issues/682)) ([e175cc2](https://github.com/albert-labs/albert-python/commit/e175cc20a167215e1efef5843e828ff11935feea))

## [1.45.0](https://github.com/albert-labs/albert-python/compare/v1.44.0...v1.45.0) (2026-08-14)


### Features

* added name for designruns ([#679](https://github.com/albert-labs/albert-python/issues/679)) ([a466d02](https://github.com/albert-labs/albert-python/commit/a466d0206e0a024a27859583422c76b997b65696))

## [1.44.0](https://github.com/albert-labs/albert-python/compare/v1.43.1...v1.44.0) (2026-08-13)


### Features

* add space_filling design-run SDK surface ([#677](https://github.com/albert-labs/albert-python/issues/677)) ([84bf374](https://github.com/albert-labs/albert-python/commit/84bf37407dfb1f0db85c3b4364c3a2f22bba289a))


### Bug Fixes

* **data_templates:** apply default number validation on add ([#675](https://github.com/albert-labs/albert-python/issues/675)) ([30f294c](https://github.com/albert-labs/albert-python/commit/30f294c57ca97d2458dfe420f556ec703564dafe))


### Documentation

* clarify service filter behavior in custom fields list docstring ([#629](https://github.com/albert-labs/albert-python/issues/629)) ([a581afa](https://github.com/albert-labs/albert-python/commit/a581afa7bd50bb5bcbed7b91f901518acb490eb4))

## [1.43.1](https://github.com/albert-labs/albert-python/compare/v1.43.0...v1.43.1) (2026-08-12)


### Bug Fixes

* agent-safety docstring + search-model tolerance fixes from alpha feedback RCA ([#666](https://github.com/albert-labs/albert-python/issues/666)) ([56f83af](https://github.com/albert-labs/albert-python/commit/56f83afb4a9226235cb90b2d89c4452799a17517))

## [1.43.0](https://github.com/albert-labs/albert-python/compare/v1.42.0...v1.43.0) (2026-08-12)


### Features

* **attachments:** add upload_and_attach_script_to_data_template ([#662](https://github.com/albert-labs/albert-python/issues/662)) ([e3047b9](https://github.com/albert-labs/albert-python/commit/e3047b9f3ad783f71122031a6d9dcbe7eac7da97))


### Bug Fixes

* **lots:** type inventory_on_hand filter as enum ([#669](https://github.com/albert-labs/albert-python/issues/669)) ([c3efb2a](https://github.com/albert-labs/albert-python/commit/c3efb2a1dbcf516a680cbdc81e337e7cc5b20fc6))
* **projects:** support ACL updates via update() ([#668](https://github.com/albert-labs/albert-python/issues/668)) ([5652e31](https://github.com/albert-labs/albert-python/commit/5652e3138f1dc62a7ea3925b160f307ee9a3395b))
* **sheets:** omit referenceId so new formula columns aren't dropped ([#630](https://github.com/albert-labs/albert-python/issues/630)) ([b70d07e](https://github.com/albert-labs/albert-python/commit/b70d07e43cc65e3826dcdbb72d0fde8a3e868848))
* **substance_v4:** stop search pagination at final page ([#663](https://github.com/albert-labs/albert-python/issues/663)) ([4f49c67](https://github.com/albert-labs/albert-python/commit/4f49c67c3d19f978e0ba0ad67fe83938da372b04))

## [1.42.0](https://github.com/albert-labs/albert-python/compare/v1.41.0...v1.42.0) (2026-08-06)


### Features

* optional ChatSessionRef on design run create ([#660](https://github.com/albert-labs/albert-python/issues/660)) ([ba85f4c](https://github.com/albert-labs/albert-python/commit/ba85f4c516f31ae14e054af46a494393e6fb913f))

## [1.41.0](https://github.com/albert-labs/albert-python/compare/v1.40.0...v1.41.0) (2026-08-05)


### Features

* **substance_v4, attributes:** promote substance v4 and attributes to stable ([#549](https://github.com/albert-labs/albert-python/issues/549)) ([92757b8](https://github.com/albert-labs/albert-python/commit/92757b8b58d497599b75909f4206ee4f2cfcf6a3))


### Bug Fixes

* **inventory:** preserve metadata list item names ([#658](https://github.com/albert-labs/albert-python/issues/658)) ([98798c2](https://github.com/albert-labs/albert-python/commit/98798c2b1af55881da949abbf097fc8a49b3bfdb))
* **lots:** add workflow_id update support ([#656](https://github.com/albert-labs/albert-python/issues/656)) ([f9773f2](https://github.com/albert-labs/albert-python/commit/f9773f2077f901decb1ae83cbf5441c44c90fbb9))
* **sheets:** use None default for Design.state field ([#657](https://github.com/albert-labs/albert-python/issues/657)) ([f488d01](https://github.com/albert-labs/albert-python/commit/f488d019e05445b16060447c55772b46153e6fb8))

## [1.40.0](https://github.com/albert-labs/albert-python/compare/v1.39.0...v1.40.0) (2026-07-31)


### Features

* **attachments:** add upload_and_attach_document_to_inventory_item ([#618](https://github.com/albert-labs/albert-python/issues/618)) ([1dc3145](https://github.com/albert-labs/albert-python/commit/1dc3145a4d75d1e7c864fda104d0355e6ec52e00))


### Bug Fixes

* **pricings:** support default field via update ([#653](https://github.com/albert-labs/albert-python/issues/653)) ([b0dfc0c](https://github.com/albert-labs/albert-python/commit/b0dfc0cfb06b63f91e4344b9b5f5ec197312e216))
* **sdk:** tolerate malformed entity-link metadata in parameter groups ([#650](https://github.com/albert-labs/albert-python/issues/650)) ([4f71ae9](https://github.com/albert-labs/albert-python/commit/4f71ae9d62366f9c1c509ec9a253d4f2f28baa9b))

## [1.39.0](https://github.com/albert-labs/albert-python/compare/v1.38.2...v1.39.0) (2026-07-29)


### Features

* **search:** add filters, metadata_filters, and SearchItem fields ([#636](https://github.com/albert-labs/albert-python/issues/636)) ([4557a03](https://github.com/albert-labs/albert-python/commit/4557a03765150ff26f9a93258b78f4503a98d751))

## [1.38.2](https://github.com/albert-labs/albert-python/compare/v1.38.1...v1.38.2) (2026-07-29)


### Bug Fixes

* **cas:** batch PATCH updates to respect 9-item API limit ([#646](https://github.com/albert-labs/albert-python/issues/646)) ([5d70ff8](https://github.com/albert-labs/albert-python/commit/5d70ff88e9ab7a48dc4f6290c0527f290b836123))
* **locations:** exclude read-only fields from create payload ([#649](https://github.com/albert-labs/albert-python/issues/649)) ([e623176](https://github.com/albert-labs/albert-python/commit/e62317637e481dffe55273c7b758cd745238bebf))


### Documentation

* clarify workflow registration and WFL1 default ([#637](https://github.com/albert-labs/albert-python/issues/637)) ([919fd7f](https://github.com/albert-labs/albert-python/commit/919fd7f75ae9a3f27c947e0e6ad482a6a8fc984b))
* **lots:** document create-required fields on Lot and create() ([#632](https://github.com/albert-labs/albert-python/issues/632)) ([68ecc51](https://github.com/albert-labs/albert-python/commit/68ecc51bf52a0c8cf11893098bde3a35e929d20e))

## [1.38.1](https://github.com/albert-labs/albert-python/compare/v1.38.0...v1.38.1) (2026-07-27)


### Bug Fixes

* **sheets:** allow first PRG on empty Process Design ([#644](https://github.com/albert-labs/albert-python/issues/644)) ([b2e2acd](https://github.com/albert-labs/albert-python/commit/b2e2acdb1ea4ea9d7fb7a96e1be03b88b1abb5ae))

## [1.38.0](https://github.com/albert-labs/albert-python/compare/v1.37.1...v1.38.0) (2026-07-27)


### Features

* add has_more to AlbertPaginator + Sheet.add_parameter_group_row (AI-1086, AI-1087, AI-1071) ([#635](https://github.com/albert-labs/albert-python/issues/635)) ([7929e46](https://github.com/albert-labs/albert-python/commit/7929e46f32622d71a88e1a8f2c4ace3f9b59cf79))

## [1.37.1](https://github.com/albert-labs/albert-python/compare/v1.37.0...v1.37.1) (2026-07-24)


### Performance Improvements

* **tests:** parallelize integration test suite with pytest-xdist ([#633](https://github.com/albert-labs/albert-python/issues/633)) ([58e3df0](https://github.com/albert-labs/albert-python/commit/58e3df0595b8ef4b3ea3cd85a3ff0e0b0d4f2ba2))


### Documentation

* **smart-projects:** clarify project-bound create-and-assign flow ([#641](https://github.com/albert-labs/albert-python/issues/641)) ([80dee12](https://github.com/albert-labs/albert-python/commit/80dee12a0c9720689d795a27fc93c2464f4dfa01))

## [1.37.0](https://github.com/albert-labs/albert-python/compare/v1.36.1...v1.37.0) (2026-07-23)


### Features

* **design-runs:** add validate preflight method ([#638](https://github.com/albert-labs/albert-python/issues/638)) ([20b77f7](https://github.com/albert-labs/albert-python/commit/20b77f735b8f48c113ca88467dbb5482c9284caa))

## [1.36.1](https://github.com/albert-labs/albert-python/compare/v1.36.0...v1.36.1) (2026-07-20)


### Bug Fixes

* **resources:** support date and timestamp field formats ([#623](https://github.com/albert-labs/albert-python/issues/623)) ([fb382bc](https://github.com/albert-labs/albert-python/commit/fb382bc54f5634c214c8e4d2375665436416e779))

## [1.36.0](https://github.com/albert-labs/albert-python/compare/v1.35.0...v1.36.0) (2026-07-17)


### Features

* SDK support for api-designruns ([#626](https://github.com/albert-labs/albert-python/issues/626)) ([b38e03a](https://github.com/albert-labs/albert-python/commit/b38e03adaa3afa97263d82b9f963a23e55a1b0b2))

## [1.35.0](https://github.com/albert-labs/albert-python/compare/v1.34.1...v1.35.0) (2026-07-17)


### Features

* add label template and PDF generator collections ([#625](https://github.com/albert-labs/albert-python/issues/625)) ([0bc3e1b](https://github.com/albert-labs/albert-python/commit/0bc3e1bac7103b03b665994b481da4cbf50f4898))

## [1.34.1](https://github.com/albert-labs/albert-python/compare/v1.34.0...v1.34.1) (2026-07-17)


### Bug Fixes

* **cas:** hydrate list metadata names and send entity links on PATCH ([#621](https://github.com/albert-labs/albert-python/issues/621)) ([ca97f8e](https://github.com/albert-labs/albert-python/commit/ca97f8ed27a4c88a31667aebf9ffd8684e1ce769))
* **inventory:** dedup when company is an entity link ([#584](https://github.com/albert-labs/albert-python/issues/584)) ([6b40de7](https://github.com/albert-labs/albert-python/commit/6b40de79fd692f519ddcd8d3ad8125eb48cc6b90))
* **property-data:** handle empty response on get_properties_on_inventory ([#613](https://github.com/albert-labs/albert-python/issues/613)) ([69f4c23](https://github.com/albert-labs/albert-python/commit/69f4c238f42f361a8251485de7a1bf705ed1435e))
* **tasks:** use FINAL workflow id when updating block workflow ([#622](https://github.com/albert-labs/albert-python/issues/622)) ([58d5ca4](https://github.com/albert-labs/albert-python/commit/58d5ca4bb4a7989d9bf79157f8a6849353c7a74f))
* **units:** match unit names case-insensitively in get_or_create ([#614](https://github.com/albert-labs/albert-python/issues/614)) ([3268c35](https://github.com/albert-labs/albert-python/commit/3268c35dab78031b9b25017672f75000c569d2b0))


### Documentation

* upgrade docstrings across collections and resources ([#619](https://github.com/albert-labs/albert-python/issues/619)) ([921e3a0](https://github.com/albert-labs/albert-python/commit/921e3a023b8caf2563b7a3b947d939765612d923))

## [1.34.0](https://github.com/albert-labs/albert-python/compare/v1.33.0...v1.34.0) (2026-07-10)


### Features

* **chats:** add plan and permission component types and action fields ([#589](https://github.com/albert-labs/albert-python/issues/589)) ([ac71e18](https://github.com/albert-labs/albert-python/commit/ac71e18c1df02a7f999ab30f5edf2b9d5854bdd5))


### Bug Fixes

* **cas:** skip PATCH when no updatable fields changed ([#615](https://github.com/albert-labs/albert-python/issues/615)) ([e84dac6](https://github.com/albert-labs/albert-python/commit/e84dac6b3147f756c3781f71db5eb7886a736eb3))

## [1.33.0](https://github.com/albert-labs/albert-python/compare/v1.32.1...v1.33.0) (2026-07-08)


### Features

* **btdataset:** add targets to BTDatasetReferences ([#609](https://github.com/albert-labs/albert-python/issues/609)) ([89d7021](https://github.com/albert-labs/albert-python/commit/89d7021b2f28d66434f6682687f3bb7c18b7d98e))


### Bug Fixes

* add attachments field to ChatMessage ([#588](https://github.com/albert-labs/albert-python/issues/588)) ([c06ba6e](https://github.com/albert-labs/albert-python/commit/c06ba6e12050e155dfb689ea703a9d3ffb1aff9f))
* **chats:** add attachments field to ChatMessage ([c06ba6e](https://github.com/albert-labs/albert-python/commit/c06ba6e12050e155dfb689ea703a9d3ffb1aff9f))
* **ci:** route manifest-file per target branch in release-please workflow ([#594](https://github.com/albert-labs/albert-python/issues/594)) ([cc1778b](https://github.com/albert-labs/albert-python/commit/cc1778bf653c4b701bfc75a5dc5efb2f229587a5))
* **ci:** trigger claude review workflows only on PR state changes ([#597](https://github.com/albert-labs/albert-python/issues/597)) ([8abce3f](https://github.com/albert-labs/albert-python/commit/8abce3fe15b5719f4f5f7cecc6fcbb21e9c9491a))

## [1.32.1](https://github.com/albert-labs/albert-python/compare/v1.32.0...v1.32.1) (2026-07-06)


### Bug Fixes

* **parameter-groups:** add missing timestamp DataType enum value ([#590](https://github.com/albert-labs/albert-python/issues/590)) ([e143327](https://github.com/albert-labs/albert-python/commit/e1433274ccabdeee3f152975ca394277dfb5ad5d))

## [1.32.0](https://github.com/albert-labs/albert-python/compare/v1.31.0...v1.32.0) (2026-07-03)


### Features

* **notebooks:** add append_blocks to safely add blocks ([#581](https://github.com/albert-labs/albert-python/issues/581)) ([87fddc0](https://github.com/albert-labs/albert-python/commit/87fddc0793e0d4da24af71a545f6eed4733728da))
* **session:** add configurable request timeout ([#572](https://github.com/albert-labs/albert-python/issues/572)) ([960f1de](https://github.com/albert-labs/albert-python/commit/960f1de714a852990548ee691f3886fa14fc9016))


### Bug Fixes

* **ci:** harden and upgrade claude-code workflows ([#586](https://github.com/albert-labs/albert-python/issues/586)) ([4a70bd3](https://github.com/albert-labs/albert-python/commit/4a70bd388ecfcfd220b10165ab632f967f065a20))
* **data-templates:** correct payload for datacolumn delete in update() ([#585](https://github.com/albert-labs/albert-python/issues/585)) ([a9cbe5d](https://github.com/albert-labs/albert-python/commit/a9cbe5d461ef12d6efdc29599386e1a9afaafcfe))
* **synthesis:** omit null smiles and default blockId on create ([#580](https://github.com/albert-labs/albert-python/issues/580)) ([0f63644](https://github.com/albert-labs/albert-python/commit/0f63644032d62c00fd122e0730888bb5c08c72b9))

## [1.31.0](https://github.com/albert-labs/albert-python/compare/v1.30.1...v1.31.0) (2026-07-01)


### Features

* **customfields:** date-and-datetime-type ([#577](https://github.com/albert-labs/albert-python/issues/577)) ([f3d2182](https://github.com/albert-labs/albert-python/commit/f3d21826b424ecf02b3f7fadf06151e525f154ba))


### Bug Fixes

* **property-data:** make PTD search result trial optional ([#576](https://github.com/albert-labs/albert-python/issues/576)) ([aeffc1d](https://github.com/albert-labs/albert-python/commit/aeffc1d587362d479428ab9d7fcac17ea6660788))
* **property-data:** type PropertyDataResult.trial as Any ([#578](https://github.com/albert-labs/albert-python/issues/578)) ([34512bc](https://github.com/albert-labs/albert-python/commit/34512bc209c230e8c9909e440c6848d18e929b80))
* **resources:** tolerate None in Lot serializers and KetcherContent.data ([#563](https://github.com/albert-labs/albert-python/issues/563)) ([25ec5e7](https://github.com/albert-labs/albert-python/commit/25ec5e706bc5ce43ffb06b0b3784d08e57fba15c))

## [1.30.1](https://github.com/albert-labs/albert-python/compare/v1.30.0...v1.30.1) (2026-06-29)


### Bug Fixes

* **patch:** leave unset fields untouched in update payloads ([#561](https://github.com/albert-labs/albert-python/issues/561)) ([0642e94](https://github.com/albert-labs/albert-python/commit/0642e94cd420f227a48be0f855918a11632cb714))
* **property_data:** type storage_key and athena on PropertyData ([#570](https://github.com/albert-labs/albert-python/issues/570)) ([ede4a83](https://github.com/albert-labs/albert-python/commit/ede4a83b677f1d7cdc2698f27e1c3fc3f4dd11ca))
* **property-data:** accept numeric values in TaskPropertyCreate.value ([#564](https://github.com/albert-labs/albert-python/issues/564)) ([e23ce3e](https://github.com/albert-labs/albert-python/commit/e23ce3ee052c045dc1e6acf3f5239002ace5c179))
* **substance:** default catch_errors=True in get_by_id and relax count assertions ([#569](https://github.com/albert-labs/albert-python/issues/569)) ([6c22ba3](https://github.com/albert-labs/albert-python/commit/6c22ba38d12e4aac99dea3d9b24459ca6e6428f3))
* **workflows:** handle duplicate detection and relax intervals validator ([#568](https://github.com/albert-labs/albert-python/issues/568)) ([93cba60](https://github.com/albert-labs/albert-python/commit/93cba607603f13b3d31979017120c179ab29fa96))

## [1.30.0](https://github.com/albert-labs/albert-python/compare/v1.29.1...v1.30.0) (2026-06-24)


### Features

* **chats:** add pageContext to ChatMessage (AI-637) ([#556](https://github.com/albert-labs/albert-python/issues/556)) ([301a7d9](https://github.com/albert-labs/albert-python/commit/301a7d94b9022e1a03370f5f0453c5f18747ec44))
* **smart_dataset:** add pagination to get_all ([#555](https://github.com/albert-labs/albert-python/issues/555)) ([c46096e](https://github.com/albert-labs/albert-python/commit/c46096e7f39ad97c8d5f239f3f6ae24e42c73429))


### Bug Fixes

* **custom_fields:** correct PATCH operation/oldValue handling for unset fields ([#557](https://github.com/albert-labs/albert-python/issues/557)) ([f4b5d76](https://github.com/albert-labs/albert-python/commit/f4b5d76faa26c105cc0156b0321f07914278c525))
* **exceptions:** make AlbertHTTPError picklable for Ray/multiprocessing contexts ([#560](https://github.com/albert-labs/albert-python/issues/560)) ([22579d1](https://github.com/albert-labs/albert-python/commit/22579d1e66fef775fdc0f2c7f82b8d946fb98402))
* **metadata:** replace list-valued metadata in a single update ([#558](https://github.com/albert-labs/albert-python/issues/558)) ([59dc385](https://github.com/albert-labs/albert-python/commit/59dc3850edea69cfaf90802a00c14e874af07a45))
* **units:** patch synonyms as item-level add/delete operations ([#559](https://github.com/albert-labs/albert-python/issues/559)) ([30e64c5](https://github.com/albert-labs/albert-python/commit/30e64c5412bdf39adde49ac5d570563513bf63b8))


### Documentation

* **agents:** forbid manual version bumps; release-please owns versioning ([#551](https://github.com/albert-labs/albert-python/issues/551)) ([bfffd17](https://github.com/albert-labs/albert-python/commit/bfffd17591393d8ab7a9b9d4d0404f59b1aede04))

## [1.29.1](https://github.com/albert-labs/albert-python/compare/v1.29.0...v1.29.1) (2026-06-17)


### Bug Fixes

* **attachments:** accept unknown category values gracefully ([#552](https://github.com/albert-labs/albert-python/issues/552)) ([96c701e](https://github.com/albert-labs/albert-python/commit/96c701e01cba3c1297b646a6bf276d33910e32d8))
* **chats:** add DOCUMENT_CITATION component type AI-655 ([#538](https://github.com/albert-labs/albert-python/issues/538)) ([e761ce4](https://github.com/albert-labs/albert-python/commit/e761ce40c3a1d1b0b8ab9028351a0bee3e000a36))
* **inventory:** add InventoryMergeModule enum for merge modules parameter ([#542](https://github.com/albert-labs/albert-python/issues/542)) ([91d990c](https://github.com/albert-labs/albert-python/commit/91d990caa6c4d09d2c01bb0786a7cbfe9c03060a))

## [1.29.0](https://github.com/albert-labs/albert-python/compare/v1.28.0...v1.29.0) (2026-06-12)


### Features

* **targets:** widen TargetParameter.value to operator/value-pair with legacy coercion ([#539](https://github.com/albert-labs/albert-python/issues/539)) ([ae1a99d](https://github.com/albert-labs/albert-python/commit/ae1a99de628035bc227eb87893afb60c5eee4364))

## [1.28.0](https://github.com/albert-labs/albert-python/compare/v1.27.0...v1.28.0) (2026-06-12)


### Features

* **activities:** add search() method ([#547](https://github.com/albert-labs/albert-python/issues/547)) ([c6f8572](https://github.com/albert-labs/albert-python/commit/c6f85722d0ff3ce3a27e23810a44b489470b5a1e))
* **parameter_groups:** support User-type special parameter values ([#543](https://github.com/albert-labs/albert-python/issues/543)) ([f1e3b79](https://github.com/albert-labs/albert-python/commit/f1e3b79e1779cd4faf74fce98f11a96e4bdb2672))
* **sheets:** row grouping, new column/row types, and fixes from PR [#267](https://github.com/albert-labs/albert-python/issues/267) ([#528](https://github.com/albert-labs/albert-python/issues/528)) ([3fe9642](https://github.com/albert-labs/albert-python/commit/3fe9642034a4d53c00e10bc402a5a21adb0cfb00))


### Bug Fixes

* **inventory:** cast int values to str in InventorySpecValue validator ([#534](https://github.com/albert-labs/albert-python/issues/534)) ([dc0f0ad](https://github.com/albert-labs/albert-python/commit/dc0f0adb87777f77818fa60eeefc2be3cf72d242))
* **inventory:** expose inventory_on_hand on InventoryItem ([#536](https://github.com/albert-labs/albert-python/issues/536)) ([1a686cd](https://github.com/albert-labs/albert-python/commit/1a686cd5cd7d4371a1b3dfae71aae71ef4d9b078)), closes [#533](https://github.com/albert-labs/albert-python/issues/533)
* **users:** add witnesser field to User model ([#540](https://github.com/albert-labs/albert-python/issues/540)) ([0a95cda](https://github.com/albert-labs/albert-python/commit/0a95cda769a3ab2cb574b9cdbb42d38fa859642f))
* **workflows:** back-fill prgPrmRowId when user supplies explicit setpoints ([#545](https://github.com/albert-labs/albert-python/issues/545)) ([7554481](https://github.com/albert-labs/albert-python/commit/75544815bcc98045474cf4b265c93609d3e121be))

## [1.27.0](https://github.com/albert-labs/albert-python/compare/v1.26.0...v1.27.0) (2026-06-08)


### Features

* **attachments:** add get_jurisdiction_codes and get_language_codes methods ([#524](https://github.com/albert-labs/albert-python/issues/524)) ([1f75c33](https://github.com/albert-labs/albert-python/commit/1f75c330904bcc74595c6581146ab1437d22d545))
* **tasks:** support updating project via tasks.update() ([#529](https://github.com/albert-labs/albert-python/issues/529)) ([16f4feb](https://github.com/albert-labs/albert-python/commit/16f4feb9011f95b4db6d68e2529d8d7cc5a5c8e3))


### Bug Fixes

* **custom_fields:** align customEntityCategory patch ops with new API semantics ([#526](https://github.com/albert-labs/albert-python/issues/526)) ([9692d8b](https://github.com/albert-labs/albert-python/commit/9692d8bb117280054d7a15d7953743adc97dafa5))
* **sheets:** fix leftmost_pinned_column causing silent wksSequence drop ([#525](https://github.com/albert-labs/albert-python/issues/525)) ([55d3a32](https://github.com/albert-labs/albert-python/commit/55d3a32d878cf64c18b36e2586c54da28d40fcb0))

## [1.26.0](https://github.com/albert-labs/albert-python/compare/v1.25.1...v1.26.0) (2026-06-05)


### Features

* support smart projects ([#523](https://github.com/albert-labs/albert-python/issues/523)) ([5d42f9a](https://github.com/albert-labs/albert-python/commit/5d42f9a302553eab6f4236bd3f2a28104d8e5523))


### Bug Fixes

* **HazardSymbol:** fixing hazard symbol status ([#519](https://github.com/albert-labs/albert-python/issues/519)) ([be64a05](https://github.com/albert-labs/albert-python/commit/be64a05e58cc104f43b749267528e4a8f7119eea))
* **sheets:** add colSizeMode field to Sheet model ([#497](https://github.com/albert-labs/albert-python/issues/497)) ([b53604e](https://github.com/albert-labs/albert-python/commit/b53604e2c4e62b0eaf34f04ce2f1b26f3cb229e2))

## [1.25.1](https://github.com/albert-labs/albert-python/compare/v1.25.0...v1.25.1) (2026-05-22)


### Bug Fixes

* **workflows:** allow Special parameters to have Intervals ([#508](https://github.com/albert-labs/albert-python/issues/508)) ([167b8d4](https://github.com/albert-labs/albert-python/commit/167b8d4dd54a02b5f3c114e7354c3a058202fe5f))

## [1.25.0](https://github.com/albert-labs/albert-python/compare/v1.24.0...v1.25.0) (2026-05-18)


### Features

* add support for get_data ([#488](https://github.com/albert-labs/albert-python/issues/488)) ([f6e5ae8](https://github.com/albert-labs/albert-python/commit/f6e5ae8249cec8b0acbe52866ea22657bec56185))
* **smartdatasets:** adds optional parent-id to smartdatasets for inheriting project ACL policy ([#506](https://github.com/albert-labs/albert-python/issues/506)) ([29600d1](https://github.com/albert-labs/albert-python/commit/29600d1387a34b5bacbfbaed38c0c9f1377f45ca))

## [1.24.0](https://github.com/albert-labs/albert-python/compare/v1.23.1...v1.24.0) (2026-05-18)


### Features

* **cas:** cap get_by_number partial-match pagination to avoid OpenSearch 500 ([#505](https://github.com/albert-labs/albert-python/issues/505)) ([cc4f03c](https://github.com/albert-labs/albert-python/commit/cc4f03cc8956a35c6b520041979767e798dfcf3d))
* **chats:** add TOOL_CALL and ERROR to ChatComponentType [SDK-50] ([#502](https://github.com/albert-labs/albert-python/issues/502)) ([5c21d50](https://github.com/albert-labs/albert-python/commit/5c21d50dac091c2a1788899eafb183f458bbe5da))
* **sheets:** add is_column_right field to Sheet model ([75327db](https://github.com/albert-labs/albert-python/commit/75327dbcf95f8226c081efa23f102bd9503302fa))
* support parent id on targets ([#504](https://github.com/albert-labs/albert-python/issues/504)) ([fcc40a0](https://github.com/albert-labs/albert-python/commit/fcc40a084e1982a14c5cb3492db3c5b9871d1f5d))


### Bug Fixes

* **data_templates:** workaround backend s3key bug in calculation update test ([#498](https://github.com/albert-labs/albert-python/issues/498)) ([669a1db](https://github.com/albert-labs/albert-python/commit/669a1dbe89025fe54a10d3b6cc610f7dd57ec4fc))
* **parameter_groups:** assign enum IDs and fix search item model ([#485](https://github.com/albert-labs/albert-python/issues/485)) ([5d13cb9](https://github.com/albert-labs/albert-python/commit/5d13cb9efac31e847a4207c3a9b1f781131ceb54))
* **sheets:** add is_column_right field to Sheet model ([#484](https://github.com/albert-labs/albert-python/issues/484)) ([75327db](https://github.com/albert-labs/albert-python/commit/75327dbcf95f8226c081efa23f102bd9503302fa))
* **sheets:** scope recolor_column test to product design cells ([#500](https://github.com/albert-labs/albert-python/issues/500)) ([a37156b](https://github.com/albert-labs/albert-python/commit/a37156bcfcd9cd14ee59d9344110b9f2b6bbdbc9))
* **tasks:** add property blocks support to BatchTask ([#499](https://github.com/albert-labs/albert-python/issues/499)) ([e1b4fa0](https://github.com/albert-labs/albert-python/commit/e1b4fa0077e0d610b344c954956d40b2c426ed00))


### Documentation

* **agents:** clarify conventional commit type usage ([7de25ba](https://github.com/albert-labs/albert-python/commit/7de25babcba56f8b646870a3dc3f02ea4a3583fb))
* **enums:** document shared enums and add to SDK reference ([#496](https://github.com/albert-labs/albert-python/issues/496)) ([56b5452](https://github.com/albert-labs/albert-python/commit/56b5452b5fc60286ac4e077c8e94775c17756eb5)), closes [#489](https://github.com/albert-labs/albert-python/issues/489)

## [1.23.1](https://github.com/albert-labs/albert-python/compare/v1.23.0...v1.23.1) (2026-05-12)


### Bug Fixes

* **session:** handle None params in _encode_query_params ([#490](https://github.com/albert-labs/albert-python/issues/490)) ([2baea92](https://github.com/albert-labs/albert-python/commit/2baea9205177e15c1ea0c71c863e58b7412bf493))

## [1.23.0](https://github.com/albert-labs/albert-python/compare/v1.22.1...v1.23.0) (2026-05-05)


### Features

* AsyncAlbert client, chat collections, and smart datasets ([#482](https://github.com/albert-labs/albert-python/issues/482)) ([e0efaeb](https://github.com/albert-labs/albert-python/commit/e0efaeb3dd8138cfa0fe6deb4b0e0bbaccbee57c))
* **data_columns:** add get_or_create method to DataColumnCollection ([#478](https://github.com/albert-labs/albert-python/issues/478)) ([d838de9](https://github.com/albert-labs/albert-python/commit/d838de932533ee866ceebab612f6a2f6927fd17d))
* **parameter_groups:** add required field to ParameterValue with patch support ([#480](https://github.com/albert-labs/albert-python/issues/480)) ([5101fc4](https://github.com/albert-labs/albert-python/commit/5101fc4a92c22ddf6d3f62dc8c7de51ef5b6a4af)), closes [#479](https://github.com/albert-labs/albert-python/issues/479)


### Bug Fixes

* **lots:** skip no-op patches in adjust() and transfer() ([#447](https://github.com/albert-labs/albert-python/issues/447)) ([09ea79c](https://github.com/albert-labs/albert-python/commit/09ea79ca27d442be83b66ea762ee4055fb521e1e))


### Documentation

* **parameter_groups:** fix ParameterValue docstring accuracy ([#477](https://github.com/albert-labs/albert-python/issues/477)) ([5520198](https://github.com/albert-labs/albert-python/commit/552019893c28be5bf7b519a6dd2010c7b2a657b0))
* **tasks:** clarify task_id and albert_id search parameters ([#476](https://github.com/albert-labs/albert-python/issues/476)) ([df70231](https://github.com/albert-labs/albert-python/commit/df70231b4ff9ddc9b36326a2ff32a68773ac78a1))

## [1.23.0-beta10](https://github.com/albert-labs/albert-python/compare/v1.23.0-beta9...v1.23.0-beta10) (2026-04-13)


### Bug Fixes

* **specs:** allowed float reference values ([#469](https://github.com/albert-labs/albert-python/issues/469)) ([0063dfb](https://github.com/albert-labs/albert-python/commit/0063dfb44ff3707bf8b4012b8c7e1c81d92dac11))

## [1.23.0-beta9](https://github.com/albert-labs/albert-python/compare/v1.23.0-beta8...v1.23.0-beta9) (2026-04-09)


### Features

* **chats:** add last_message_at field to ChatSession ([#467](https://github.com/albert-labs/albert-python/issues/467)) ([a25fa63](https://github.com/albert-labs/albert-python/commit/a25fa63f27cf4170de54de7d4a3d318b770ef7ce))

## [1.23.0-beta8](https://github.com/albert-labs/albert-python/compare/v1.22.1...v1.23.0-beta8) (2026-04-09)


### Features

* **chat:** add AsyncAlbert client with chat collections ([#414](https://github.com/albert-labs/albert-python/issues/414)) ([36017af](https://github.com/albert-labs/albert-python/commit/36017afeb29af2a9ff39158c64ecabae84925236))
* **chats:** add update, delete, flags, and session/folder enhancements ([#453](https://github.com/albert-labs/albert-python/issues/453)) ([8051289](https://github.com/albert-labs/albert-python/commit/8051289d55efd52fab7a0116b5ee94fe66f45475))


### Bug Fixes

* **chats:** allow clearing parentId by passing None to session update ([#465](https://github.com/albert-labs/albert-python/issues/465)) ([42d3943](https://github.com/albert-labs/albert-python/commit/42d39431967b89c11cf26f345aa6183edbcec1d0))
* **lots:** skip no-op patches in adjust() and transfer() ([#447](https://github.com/albert-labs/albert-python/issues/447)) ([09ea79c](https://github.com/albert-labs/albert-python/commit/09ea79ca27d442be83b66ea762ee4055fb521e1e))
* patch smartdatasets ([#422](https://github.com/albert-labs/albert-python/issues/422)) ([3741c17](https://github.com/albert-labs/albert-python/commit/3741c17268c493e5260c993af20ec1b0d469e1f0))
* **release:** configure pre-release behavior for next branch ([d90ff83](https://github.com/albert-labs/albert-python/commit/d90ff830eb45e137aa5be08508e9e7f71adad021))
* **smartdatasets:** add missing building state to smart datasets ([#442](https://github.com/albert-labs/albert-python/issues/442)) ([9620b11](https://github.com/albert-labs/albert-python/commit/9620b1184840dae995fc0580e8c2614be7f5bb9f))
* **smartdatasets:** allowed no-op patch ([#430](https://github.com/albert-labs/albert-python/issues/430)) ([db22f81](https://github.com/albert-labs/albert-python/commit/db22f8182c6baa4339c39117b8e3415fa656975d))
* **smartdatasets:** updated PATCH contract ([#426](https://github.com/albert-labs/albert-python/issues/426)) ([66e29e0](https://github.com/albert-labs/albert-python/commit/66e29e0488df813d30fcb7ab720e834f66b00ba9))


### Miscellaneous Chores

* prepare beta ([42a1580](https://github.com/albert-labs/albert-python/commit/42a15808e58e9d25380f4e1deda3acfb72c7c251))
* prepare beta ([0eaf60a](https://github.com/albert-labs/albert-python/commit/0eaf60a0b7f8f89a931026a576f9342aa20f69ad))
* prepare beta ([3f4bc0a](https://github.com/albert-labs/albert-python/commit/3f4bc0a8fb0eaadcf3c5b3bcbd0e17c0ea9d9d24))
* prepare beta ([#423](https://github.com/albert-labs/albert-python/issues/423)) ([41352b9](https://github.com/albert-labs/albert-python/commit/41352b9446aabd9a92dacc97e7c1bf98e5706cbf))
* prepare beta ([#455](https://github.com/albert-labs/albert-python/issues/455)) ([5658c1e](https://github.com/albert-labs/albert-python/commit/5658c1e119fd7bdddaa2980261d95c826eace554))

## [1.23.0-beta6](https://github.com/albert-labs/albert-python/compare/v1.23.0-beta5...v1.23.0-beta6) (2026-04-07)


### Features

* **chats:** add update, delete, flags, and session/folder enhancements ([#453](https://github.com/albert-labs/albert-python/issues/453)) ([ebde070](https://github.com/albert-labs/albert-python/commit/ebde0702763a7c3ef0a5c955a1a79243cc58b47d))

## [1.23.0-beta5](https://github.com/albert-labs/albert-python/compare/v1.22.1...v1.23.0-beta5) (2026-04-07)


### Features

* **chat:** add AsyncAlbert client with chat collections ([#414](https://github.com/albert-labs/albert-python/issues/414)) ([53d6400](https://github.com/albert-labs/albert-python/commit/53d6400f3059ee20473d242d4d6ccddb7ef02b94))


### Bug Fixes

* patch smartdatasets ([#422](https://github.com/albert-labs/albert-python/issues/422)) ([31d5be2](https://github.com/albert-labs/albert-python/commit/31d5be2ce04bb903f3be916dda52abc6cad19013))
* **release:** configure pre-release behavior for next branch ([5637cde](https://github.com/albert-labs/albert-python/commit/5637cde42be6d97faef958b4131b8b686df54025))
* **smartdatasets:** add missing building state to smart datasets ([#442](https://github.com/albert-labs/albert-python/issues/442)) ([fac7b85](https://github.com/albert-labs/albert-python/commit/fac7b8504236743d4bdab6864e97e262e77a35d1))
* **smartdatasets:** allowed no-op patch ([#430](https://github.com/albert-labs/albert-python/issues/430)) ([be2d70d](https://github.com/albert-labs/albert-python/commit/be2d70d58b78ae4d583d7023469827bd6fba4f9b))
* **smartdatasets:** updated PATCH contract ([#426](https://github.com/albert-labs/albert-python/issues/426)) ([f9bb9ab](https://github.com/albert-labs/albert-python/commit/f9bb9abe0ebcb14d2d85d26ee717d841b63b6686))


### Miscellaneous Chores

* prepare beta ([ca8edd3](https://github.com/albert-labs/albert-python/commit/ca8edd377fc0a1f413388baf989f03ae9eb6e944))
* prepare beta ([b84fdbe](https://github.com/albert-labs/albert-python/commit/b84fdbef650bbff5f321d9746e17458adc3966cc))
* prepare beta ([#423](https://github.com/albert-labs/albert-python/issues/423)) ([eac7437](https://github.com/albert-labs/albert-python/commit/eac7437987e9c35ff0bfe5998bd73c188a3fb2d7))
* prepare beta ([#455](https://github.com/albert-labs/albert-python/issues/455)) ([1e73bb1](https://github.com/albert-labs/albert-python/commit/1e73bb1827dcc41116350f8e8cd2078d6d2618c1))

## [1.22.1](https://github.com/albert-labs/albert-python/compare/v1.22.0...v1.22.1) (2026-04-07)


### Bug Fixes

* add parent id to btinsight and btdataset ([#449](https://github.com/albert-labs/albert-python/issues/449)) ([0d17179](https://github.com/albert-labs/albert-python/commit/0d17179c3a940e95ce337bd3975ae44b509e161e))
* **cas:** fix pagination for unfiltered listing and filtered search paths ([#445](https://github.com/albert-labs/albert-python/issues/445)) ([73f5418](https://github.com/albert-labs/albert-python/commit/73f5418e03977113078b689c36f3434732aedee5))
* **lots:** support display ID format in ensure_lot_id ([#432](https://github.com/albert-labs/albert-python/issues/432)) ([a458ba4](https://github.com/albert-labs/albert-python/commit/a458ba4e9b62a62a4e02d5ad0f6bc27a7f3ecfa7))
* **lots:** support owner updates via update() ([#420](https://github.com/albert-labs/albert-python/issues/420)) ([50bbeb2](https://github.com/albert-labs/albert-python/commit/50bbeb2958c4d870a6408f2bb6f91944021f5655))

## [1.22.0](https://github.com/albert-labs/albert-python/compare/v1.21.0...v1.22.0) (2026-03-20)


### Features

* **attachments:** add attachment update support ([#404](https://github.com/albert-labs/albert-python/issues/404)) ([e7c35c0](https://github.com/albert-labs/albert-python/commit/e7c35c0b0d6253e53c35e595560221e47d033631))
* **cas:** support updating CAS metadata ([#415](https://github.com/albert-labs/albert-python/issues/415)) ([389508f](https://github.com/albert-labs/albert-python/commit/389508fe1c2e649de3c682981823c879b13b6484))
* **task:** adding option for team assignment ([#419](https://github.com/albert-labs/albert-python/issues/419)) ([7882ef3](https://github.com/albert-labs/albert-python/commit/7882ef36fc5f78ce262dbf87f0f449ba86776896))
* **teams:** add TeamsCollection for managing teams and membership ([#418](https://github.com/albert-labs/albert-python/issues/418)) ([9dfe703](https://github.com/albert-labs/albert-python/commit/9dfe703d990b4ff1c837d9aff9e55d84d2df01ba))

## [1.21.0](https://github.com/albert-labs/albert-python/compare/v1.20.0...v1.21.0) (2026-03-11)


### Features

* **data-templates:** support owner updates ([#390](https://github.com/albert-labs/albert-python/issues/390)) ([8bfa94d](https://github.com/albert-labs/albert-python/commit/8bfa94dd7067ffa79795c290e7fc759b4291aa0e))
* support targets + smartdatasets ([#389](https://github.com/albert-labs/albert-python/issues/389)) ([1e488d0](https://github.com/albert-labs/albert-python/commit/1e488d00a9bdfcf83c40756f3765995e11f32e8a))


### Bug Fixes

* **notebooks:** support CustomTemplateId (CTP) as a valid parentId ([#411](https://github.com/albert-labs/albert-python/issues/411)) ([ec7b17b](https://github.com/albert-labs/albert-python/commit/ec7b17bfcba074db8b1837f9c3eb741530d1f7d3))
* **sheets:** fixing calculation for total cell in worksheet ([#413](https://github.com/albert-labs/albert-python/issues/413)) ([b2a2a2a](https://github.com/albert-labs/albert-python/commit/b2a2a2aa0c09d7c031291a72f440fc5a137dbcc5))
* **total-cell:** fixing total cell ([b2a2a2a](https://github.com/albert-labs/albert-python/commit/b2a2a2aa0c09d7c031291a72f440fc5a137dbcc5))


### Documentation

* **collections:** improve public method docstrings ([#392](https://github.com/albert-labs/albert-python/issues/392)) ([6888c9b](https://github.com/albert-labs/albert-python/commit/6888c9b0a694310fc3205f7247ed26852781bd17))

## [1.21.0-beta2](https://github.com/albert-labs/albert-python/compare/v1.20.0...v1.21.0-beta2) (2026-03-06)


### Features

* SDK support for Smart Datasets API ([#394](https://github.com/albert-labs/albert-python/issues/394)) ([d523667](https://github.com/albert-labs/albert-python/commit/d52366763e1030ea3a832a574908392cc99166a5))
* support targets api ([#374](https://github.com/albert-labs/albert-python/issues/374)) ([012b3e4](https://github.com/albert-labs/albert-python/commit/012b3e422c7b16adb0b44003aa512c6c548f0f52))


### Bug Fixes

* **smartdatasets:** added build_state field to smartdataset record ([#407](https://github.com/albert-labs/albert-python/issues/407)) ([ba804fe](https://github.com/albert-labs/albert-python/commit/ba804fee537296861f2995f7ea71957d37dd2bbf))
* **targets:** removed data template id from target parameter ([#384](https://github.com/albert-labs/albert-python/issues/384)) ([7a12d13](https://github.com/albert-labs/albert-python/commit/7a12d13ad0c6ea0c01d22a8cc26099f3be9bead4))


### Documentation

* **collections:** improve public method docstrings ([#392](https://github.com/albert-labs/albert-python/issues/392)) ([6888c9b](https://github.com/albert-labs/albert-python/commit/6888c9b0a694310fc3205f7247ed26852781bd17))
* update beta features ([6d1dec9](https://github.com/albert-labs/albert-python/commit/6d1dec9839ec6f878224134519077a9427c47ea6))


### Miscellaneous Chores

* prepare beta ([c9a88da](https://github.com/albert-labs/albert-python/commit/c9a88da88131152ffaf2fd66976f2ecf6af72d5b))
* prepare beta ([#397](https://github.com/albert-labs/albert-python/issues/397)) ([7239cfb](https://github.com/albert-labs/albert-python/commit/7239cfb9b24a2ec120b2f84643240412704da563))
* prepare beta ([#400](https://github.com/albert-labs/albert-python/issues/400)) ([4f5a1ad](https://github.com/albert-labs/albert-python/commit/4f5a1ad7f0688cae4b86ed06e0b518ac64d22e09))
* prepare beta ([#403](https://github.com/albert-labs/albert-python/issues/403)) ([e7cf3c7](https://github.com/albert-labs/albert-python/commit/e7cf3c76918d663d18af3d7d22b8fb7492678ac9))
* prepare beta ([#408](https://github.com/albert-labs/albert-python/issues/408)) ([8c6fb27](https://github.com/albert-labs/albert-python/commit/8c6fb273d045708adfff13c6def61e75e20cdcc5))

## [1.20.0](https://github.com/albert-labs/albert-python/compare/v1.19.0...v1.20.0) (2026-03-04)


### Features

* add advanced search capabilities to datatemplates, parametergroups ([#383](https://github.com/albert-labs/albert-python/issues/383)) ([fc14149](https://github.com/albert-labs/albert-python/commit/fc14149a1da6dec67358422c6e062c9b19446564))


### Bug Fixes

* **cas_amount:** adding block for cas_caegory update ([#395](https://github.com/albert-labs/albert-python/issues/395)) ([9ab7fb3](https://github.com/albert-labs/albert-python/commit/9ab7fb3e13bf049c996cc9357261575925294f80))
* **parameters:** ensure get_or_create matches name exactly ([#380](https://github.com/albert-labs/albert-python/issues/380)) ([f741c8b](https://github.com/albert-labs/albert-python/commit/f741c8b7e1df6722db4e462300423c4374cf9f9c))

## [1.19.0](https://github.com/albert-labs/albert-python/compare/v1.18.0...v1.19.0) (2026-02-23)


### Features

* **lots:** add direct adjust and transfer actions ([#376](https://github.com/albert-labs/albert-python/issues/376)) ([23cc97d](https://github.com/albert-labs/albert-python/commit/23cc97d3793520541c2a64c9507fbba514cb4959))

## [1.18.0](https://github.com/albert-labs/albert-python/compare/v1.17.0...v1.18.0) (2026-02-19)


### Features

* **inventory:** support formula override updates ([#370](https://github.com/albert-labs/albert-python/issues/370)) ([958fd3e](https://github.com/albert-labs/albert-python/commit/958fd3e85973330cad0e31f5fe4969a3f84da548))


### Bug Fixes

* **data-templates:** handle enum and calculation column updates ([#371](https://github.com/albert-labs/albert-python/issues/371)) ([4285a49](https://github.com/albert-labs/albert-python/commit/4285a498f129e12a3a8173675a9ba141880f1c3b))

## [1.17.0](https://github.com/albert-labs/albert-python/compare/v1.16.1...v1.17.0) (2026-02-12)


### Features

* **projects:** add metadata filter search ([#369](https://github.com/albert-labs/albert-python/issues/369)) ([8e3aa67](https://github.com/albert-labs/albert-python/commit/8e3aa67f44e7b3fa4183e73986c4f4e71b61ee3c))


### Bug Fixes

* **attachments:** preserve spaces in upload filenames ([#367](https://github.com/albert-labs/albert-python/issues/367)) ([96b71c8](https://github.com/albert-labs/albert-python/commit/96b71c8df8f60f089c8861767e34b018bc73adfa))

## [1.16.1](https://github.com/albert-labs/albert-python/compare/v1.16.0...v1.16.1) (2026-02-09)

### Bug Fixes

* **attachments:** upload with unique key ([#365](https://github.com/albert-labs/albert-python/issues/365)) ([1e562d7](https://github.com/albert-labs/albert-python/commit/1e562d72f36f02e979b054574628cb2f03d6aba3))
* fetch current user via API ([#355](https://github.com/albert-labs/albert-python/issues/355)) ([8e68c6d](https://github.com/albert-labs/albert-python/commit/8e68c6d28da3466c5119ed920075309551520c15))

## [1.15.0] - 2026-02-04

### Added

* Added `CustomTemplatesCollection.create` to support creating custom templates.
* Added `CustomTemplatesCollection.update_acl` to support updating custom template ACLs.
* Added `CustomTemplatesCollection.delete` to support deleting custom templates.

### Changed

* Standardized list-parameter normalization across collection filters so scalars and
  iterables are handled consistently.

### Fixed

* Resolved custom-template ACL handling and schema parsing issues.
* Defaulted missing custom-template workflow names to a sensible value.
* Fixed enum parameter resolution to use session-level enum definitions.

## [1.14.0] - 2025-01-29

### Added

* Added `ACLContainer` model for `{class, fgclist}` ACL payloads.
* Added `WorksheetCollection.duplicate_sheet` functionality.
* Added `WorksheetCollection.create_sheet_template` functionality.
* Added a deprecation warning for `NotebookCopyACL`; formal deprecation planned for 2.0 (use `ACLContainer`).

## [1.2.0] - 2025-07-25

### Changed

* Default limit for all search() functions set to 1000 items per page

### Fixed

* Removed page_size parameter from all get_all() and search() functions for consistency

## [1.1.3] - 2025-07-23

### Added

* New activity tracking functionality ([#244] by @ventura-rivera)

* Initial release of Analytical Reports (analyticalreports) module ([#250] by @lkubie)

### Fixed

* Allow DataTemplate creation with inline parameters ([#248] by @prasad-albert)

## [1.0.1] - 2025-07-21

### Fixed

* Corrected base URL extraction for Client Credentials auth.

## [1.0.0] - 2025-07-21

### Added

* Unified AuthManager system:
  * SSO via `AlbertSSOClient` and `Albert.from_sso(...)`
  * Client Credentials via `AlbertClientCredentials` and `Albert.from_client_credentials(...)`
  * Static Token via `Albert.from_token(...)` or `ALBERT_TOKEN` environment variable
* `max_items` and `page_size` parameters added to all `get_all()` and `search()` methods for consistent, iterator-friendly pagination
* Support for `resource.hydrate()` to upgrade partial search results into fully hydrated resources
* Introduced `get_or_create(...)` method for safe idempotent creation

### Changed

* Deprecated `client_credentials` and `token` parameters in `Albert(...)`, replaced by `auth_manager`
* `create()` methods no longer perform existence checks and now raise an error if the entity already exists
* Deprecated all `list()` methods in favor of:
  * `get_all()` for detailed (hydrated) resources
  * `search()` for partial (unhydrated) resources
* Renamed `BatchDataCollection.get()` → `get_by_id()`
* Renamed `NotesCollection.list()` → `get_by_parent_id()`
* Renamed `tags.get_by_tag()` → `get_by_name()`
* Renamed all `collection.collection_exists()` → `collection.exists()`
* Renamed `InventoryInformation` model to:
  * `TaskInventoryInformation`
  * `PropertyDataInventoryInformation`
* Renamed `templates` module to `custom_templates`
